"""Connected drives on Windows, Linux and macOS, with the standard library only."""
from __future__ import annotations

import os
import shutil
import sys
from dataclasses import dataclass


@dataclass(frozen=True)
class Drive:
    path: str          # root folder: "E:\\", "/media/user/CARD", "/Volumes/CARD"
    label: str         # volume name as the user knows it
    removable: bool    # card reader, USB stick; external disks often report as fixed
    total: int = 0
    free: int = 0

    @property
    def title(self) -> str:
        return f"{self.label} ({self.path})" if self.label and self.label not in self.path else self.path


def _usage(path: str):
    try:
        usage = shutil.disk_usage(path)
        return usage.total, usage.free
    except OSError:
        return 0, 0


def _windows() -> list:
    import ctypes

    kernel32 = ctypes.windll.kernel32
    kernel32.GetDriveTypeW.argtypes = [ctypes.c_wchar_p]
    buffer = ctypes.create_unicode_buffer(512)
    length = kernel32.GetLogicalDriveStringsW(len(buffer), buffer)
    roots = [r for r in buffer[:length].split("\x00") if r]
    system = os.environ.get("SystemDrive", "C:").upper() + "\\"
    found = []
    for root in roots:
        kind = kernel32.GetDriveTypeW(root)   # 2 removable, 3 fixed, 4 network, 5 optical, 6 RAM disk
        if kind not in (2, 3, 4) or root.upper() == system:
            continue
        name = ctypes.create_unicode_buffer(261)
        mode = kernel32.SetErrorMode(1)       # no "insert a disk" box for empty card readers
        try:
            ready = kernel32.GetVolumeInformationW(ctypes.c_wchar_p(root), name, len(name), None, None, None, None, 0)
        finally:
            kernel32.SetErrorMode(mode)
        if not ready:
            continue                          # reader without a card
        total, free = _usage(root)
        found.append(Drive(root, name.value, kind == 2, total, free))
    return found


PSEUDO_FS = {"proc", "sysfs", "tmpfs", "devtmpfs", "devpts", "cgroup", "cgroup2", "overlay", "squashfs", "autofs",
             "fuse.portal", "fuse.gvfsd-fuse", "tracefs", "debugfs", "securityfs", "pstore", "bpf", "mqueue",
             "hugetlbfs", "configfs", "fusectl", "efivarfs", "ramfs", "nsfs", "binfmt_misc", "rpc_pipefs"}
USER_MOUNTS = ("/media/", "/run/media/", "/mnt/")


def parse_mounts(text: str) -> list:
    """(device, mount point, file system) of user-mounted volumes from /proc/mounts."""
    found = []
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 3:
            continue
        device, mount, fs = parts[0], parts[1].replace("\\040", " ").replace("\\011", "\t"), parts[2]
        if fs in PSEUDO_FS or not mount.startswith(USER_MOUNTS):
            continue
        if mount not in [m for _, m, _ in found]:
            found.append((device, mount, fs))
    return found


def _linux_removable(device: str) -> bool:
    name = os.path.basename(os.path.realpath(device))
    for candidate in (name, name.rstrip("0123456789"), name.rstrip("0123456789").rstrip("p")):
        flag = f"/sys/class/block/{candidate}/removable"
        try:
            with open(flag, encoding="ascii") as fh:
                if fh.read().strip() == "1":
                    return True
        except OSError:
            continue
    return name.startswith("mmcblk")


def _linux() -> list:
    try:
        with open("/proc/mounts", encoding="utf-8", errors="replace") as fh:
            mounts = parse_mounts(fh.read())
    except OSError:
        return []
    found = []
    for device, mount, _fs in mounts:
        total, free = _usage(mount)
        found.append(Drive(mount, os.path.basename(mount.rstrip("/")) or mount, _linux_removable(device), total, free))
    return found


def _mac() -> list:
    found = []
    try:
        names = sorted(os.listdir("/Volumes"))
    except OSError:
        return []
    for name in names:
        path = os.path.join("/Volumes", name)
        if name.startswith(".") or not os.path.ismount(path) or os.path.realpath(path) == "/":
            continue
        total, free = _usage(path)
        found.append(Drive(path, name, True, total, free))
    return found


def list_drives() -> list:
    """Volumes a user may want to ingest from. Never raises."""
    try:
        if sys.platform == "win32":
            return _windows()
        if sys.platform == "darwin":
            return _mac()
        return _linux()
    except Exception:  # noqa: BLE001 - a broken drive must not take the application down
        return []
