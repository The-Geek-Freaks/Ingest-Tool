"""Planning and copying: no Qt in here, so everything can be tested head-less.

The copy is built around one promise: a file that is reported as copied exists
completely at the destination, with the same content as the source, and no
file that was already there has been changed.

  * Data is written to a temporary `.part` file next to the destination and
    renamed only when it is complete (and, with verification on, read back).
  * An existing destination file is never overwritten. The same content is
    skipped, different content gets a new name (`clip_1.mp4`).
  * The source is deleted only on request and only after the destination has
    been read back and matches.
"""
from __future__ import annotations

import hashlib
import os
import shutil
import threading
import time
import uuid
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Callable, Iterable, Optional

CHUNK = 4 * 1024 * 1024
SPACE_MARGIN = 16 * 1024 * 1024

# Folders that belong to the file system or the operating system, not to the footage.
SKIP_DIRS = {
    "system volume information", "$recycle.bin", "recycler", ".trashes", ".trash", ".spotlight-v100",
    ".fseventsd", ".temporaryitems", ".documentrevisions-v100", "lost+found", ".trash-1000",
}
SKIP_FILES = {".ds_store", "thumbs.db", "desktop.ini"}
TOKENS = ("date", "year", "month", "day", "ext", "label")

# job states
PENDING, COPIED, SKIPPED, FAILED, CANCELLED = "pending", "copied", "skipped", "failed", "cancelled"


class IngestError(Exception):
    """An error with a message that is meant for the user."""


class Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Rule:
    """Files with one of the extensions go to the target folder.

    Extensions are lower case with a leading dot; "*" matches every file that no
    earlier rule took. The target may contain the tokens in TOKENS in braces.
    """
    extensions: tuple
    target: str

    @staticmethod
    def parse_extensions(text: str) -> tuple:
        """'.MP4, mov;*.mxf' -> ('.mp4', '.mov', '.mxf')"""
        found = []
        for part in text.replace(";", ",").replace(" ", ",").split(","):
            part = part.strip().lower()
            if not part:
                continue
            if part in ("*", "*.*"):
                ext = "*"
            else:
                ext = "." + part.lstrip("*").lstrip(".")
                if ext == ".":
                    continue
            if ext not in found:
                found.append(ext)
        return tuple(found)

    def matches(self, name: str) -> bool:
        ext = os.path.splitext(name)[1].lower()
        return "*" in self.extensions or (ext != "" and ext in self.extensions)

    def problems(self) -> list:
        """Reasons why this rule cannot be used (empty list: fine)."""
        found = []
        if not self.extensions:
            found.append("no_extension")
        if not self.target.strip():
            found.append("no_target")
        else:
            try:
                self.target.format(**{t: "x" for t in TOKENS})
            except (KeyError, IndexError, ValueError):
                found.append("bad_token")
        return found


@dataclass
class Options:
    verify: bool = True           # read the copy back and compare checksums
    keep_structure: bool = False  # recreate the source's sub-folders below the target
    delete_source: bool = False   # remove the source after a verified copy (needs verify)


@dataclass
class Job:
    source: Path
    target: Path                  # where the file is meant to go (may get a suffix on conflict)
    size: int
    state: str = PENDING
    message: str = ""
    final_target: Optional[Path] = None


@dataclass
class Summary:
    copied: int = 0
    skipped: int = 0
    failed: int = 0
    cancelled: int = 0
    bytes_copied: int = 0
    seconds: float = 0.0
    errors: list = field(default_factory=list)

    @property
    def ok(self) -> bool:
        return self.failed == 0 and self.cancelled == 0


# ---------------------------------------------------------------------------
# Planning
# ---------------------------------------------------------------------------
def _safe_part(text: str) -> str:
    """A volume label or extension as a folder name."""
    cleaned = "".join("_" if ch in '<>:"/\\|?*' or ord(ch) < 32 else ch for ch in text).strip(" .")
    return cleaned or "unnamed"


def expand_target(template: str, source: Path, label: str) -> Path:
    stamp = datetime.fromtimestamp(source.stat().st_mtime)
    values = {
        "date": stamp.strftime("%Y-%m-%d"), "year": stamp.strftime("%Y"), "month": stamp.strftime("%m"),
        "day": stamp.strftime("%d"), "ext": _safe_part(source.suffix.lower().lstrip(".")), "label": _safe_part(label),
    }
    return Path(os.path.expanduser(template.format(**values)))


def iter_files(root: Path) -> Iterable[Path]:
    """All regular files below root, without symbolic links and system folders."""
    stack = [root]
    while stack:
        folder = stack.pop()
        try:
            entries = sorted(os.scandir(folder), key=lambda e: e.name.lower())
        except OSError:
            continue
        for entry in entries:
            try:
                if entry.is_symlink():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    if entry.name.lower() not in SKIP_DIRS:
                        stack.append(Path(entry.path))
                elif entry.is_file(follow_symlinks=False):
                    if entry.name.lower() not in SKIP_FILES and not entry.name.startswith("._") \
                            and not entry.name.endswith(".part"):
                        yield Path(entry.path)
            except OSError:
                continue


def plan(source_root, rules: list, options: Options, label: str = "", files: Optional[Iterable] = None) -> list:
    """Jobs for every file below source_root (or for the given files) that a rule takes.

    The first matching rule wins. Files that would be copied onto themselves or
    into their own source tree position are left out.
    """
    root = Path(source_root)
    label = label or root.name or str(root)
    usable = [r for r in rules if not r.problems()]
    # A target folder may lie inside the source (card and archive on one drive).
    # What is already there must not be ingested again.
    absolute_root = Path(os.path.abspath(root))
    bases = [base for base in (_static_base(r.target) for r in usable)
             if base is not None and base != absolute_root and _is_below(base, absolute_root)]
    jobs = []
    for path in (iter_files(root) if files is None else (Path(f) for f in files)):
        rule = next((r for r in usable if r.matches(path.name)), None)
        if rule is None or any(_is_below(path, base) for base in bases):
            continue
        try:
            folder = expand_target(rule.target, path, label)
            size = path.stat().st_size
        except OSError:
            continue
        archive = Path(os.path.abspath(folder))
        if archive != absolute_root and _is_below(archive, absolute_root) and _is_below(Path(os.path.abspath(path)), archive):
            continue                         # an earlier copy inside an archive that lies in the source
        if options.keep_structure:
            try:
                folder = folder / path.parent.relative_to(root)
            except ValueError:
                pass
        target = folder / path.name
        if _same_file(path, target):
            continue
        jobs.append(Job(source=path, target=target, size=size))
    return jobs


def _static_base(template: str) -> Optional[Path]:
    """The part of a target template before its first token, as a folder."""
    head = template.split("{", 1)[0]
    if "{" in template:
        head = os.path.dirname(head)
    head = os.path.expanduser(head.strip())
    return Path(os.path.abspath(head)) if head else None


def _same_file(a: Path, b: Path) -> bool:
    try:
        return os.path.samefile(a, b)
    except OSError:
        return os.path.normcase(os.path.abspath(a)) == os.path.normcase(os.path.abspath(b))


# ---------------------------------------------------------------------------
# Copying
# ---------------------------------------------------------------------------
def file_digest(path, cancel: Optional[threading.Event] = None, progress: Optional[Callable] = None) -> str:
    digest = hashlib.blake2b(digest_size=20)
    with open(path, "rb") as fh:
        while True:
            if cancel is not None and cancel.is_set():
                raise Cancelled()
            block = fh.read(CHUNK)
            if not block:
                break
            digest.update(block)
            if progress:
                progress(len(block))
    return digest.hexdigest()


def free_name(target: Path) -> Path:
    """target, or target with _1, _2 ... before the extension if it is taken."""
    if not os.path.lexists(target):
        return target
    for number in range(1, 100000):
        candidate = target.with_name(f"{target.stem}_{number}{target.suffix}")
        if not os.path.lexists(candidate):
            return candidate
    raise IngestError(f"no free file name for {target}")


def copy_job(job: Job, options: Options, cancel: Optional[threading.Event] = None,
             progress: Optional[Callable] = None) -> Job:
    """Copy one file. Sets job.state, job.message and job.final_target; never raises.

    progress(bytes) is called for every block that is read, from the source and,
    with verification, from the copy; a verified file therefore reports twice its size.
    """
    part = None
    try:
        source, target = job.source, job.target
        try:
            stat = source.stat()
        except OSError as exc:
            raise IngestError(f"source cannot be read: {exc.strerror or exc}") from exc
        try:
            target.parent.mkdir(parents=True, exist_ok=True)
        except OSError as exc:
            raise IngestError(f"target folder cannot be created: {exc.strerror or exc}") from exc

        source_digest = None
        if os.path.lexists(target):
            if not target.is_file():
                target = free_name(target)
            elif target.stat().st_size == stat.st_size:
                if not options.verify:
                    return _done(job, SKIPPED, "exists with the same size", target)
                source_digest = file_digest(source, cancel, progress)
                if file_digest(target, cancel, progress) == source_digest:
                    _delete_source(job, options)
                    return _done(job, SKIPPED, "identical file exists", target)
                target = free_name(target)
            else:
                target = free_name(target)

        free = shutil.disk_usage(target.parent).free
        if free < stat.st_size + SPACE_MARGIN:
            raise IngestError(f"not enough space on the target: {_mb(stat.st_size)} needed, {_mb(free)} free")

        part = target.with_name(f".{target.name}.{uuid.uuid4().hex[:8]}.part")
        digest = hashlib.blake2b(digest_size=20)
        try:
            with open(source, "rb") as src, open(part, "xb") as dst:
                while True:
                    if cancel is not None and cancel.is_set():
                        raise Cancelled()
                    block = src.read(CHUNK)
                    if not block:
                        break
                    dst.write(block)
                    digest.update(block)
                    if progress:
                        progress(len(block))
                dst.flush()
                os.fsync(dst.fileno())
        except OSError as exc:
            where = "source" if not os.path.exists(source) else "copy"
            raise IngestError(f"{where} failed: {exc.strerror or exc}") from exc

        written = part.stat().st_size
        if written != stat.st_size:
            raise IngestError(f"size differs after copying ({written} of {stat.st_size} bytes)")
        if options.verify and file_digest(part, cancel, progress) != digest.hexdigest():
            raise IngestError("checksum of the copy differs from the source")
        try:
            os.utime(part, (stat.st_atime, stat.st_mtime))
        except OSError:
            pass  # some file systems refuse time stamps; the content is what counts

        target = free_name(target)      # the name may have been taken while we copied
        os.replace(part, target)
        part = None
        _delete_source(job, options)
        note = "" if target == job.target else f"saved as {target.name}"
        job.state, job.message, job.final_target = COPIED, note, target
    except Cancelled:
        job.state, job.message = CANCELLED, "cancelled"
    except IngestError as exc:
        job.state, job.message = FAILED, str(exc)
    except OSError as exc:
        job.state, job.message = FAILED, exc.strerror or str(exc)
    finally:
        if part is not None:
            try:
                os.remove(part)
            except OSError:
                pass
    return job


def _done(job, state, message, target):
    job.state, job.message, job.final_target = state, message, target
    return job


def _delete_source(job: Job, options: Options) -> None:
    """Only called after the destination has been compared with the source."""
    if options.delete_source and options.verify:
        try:
            os.remove(job.source)
        except OSError as exc:
            job.message = f"copied, but the source could not be deleted: {exc.strerror or exc}"


def _mb(size: int) -> str:
    return f"{size / 1048576:.0f} MB"


def run(jobs: list, options: Options, cancel: Optional[threading.Event] = None,
        on_job: Optional[Callable] = None, on_progress: Optional[Callable] = None) -> Summary:
    """Copy the jobs one after the other.

    on_job(index, job) is called when a job starts (state pending) and when it
    ends; on_progress(done_bytes, total_bytes) after every block, in bytes of
    source data (reading a copy back counts as the second half of its file). If the folder
    of a source disappears (card pulled), the remaining jobs fail at once
    instead of each waiting for its own error.
    """
    summary = Summary()
    total = sum(job.size for job in jobs)
    weight = 2 if options.verify else 1      # a verified file is read twice
    done = [0]                               # in bytes read, i.e. weight times the data
    started = time.monotonic()

    def report():
        if on_progress:
            on_progress(min(done[0] // weight, total), total)

    def advance(count):
        done[0] += count
        report()

    gone = None
    for index, job in enumerate(jobs):
        before = done[0]
        if cancel is not None and cancel.is_set():
            job.state, job.message = CANCELLED, "cancelled"
        elif gone is not None and _is_below(job.source, gone):
            job.state, job.message = FAILED, "source is no longer connected"
        else:
            if on_job:
                on_job(index, job)
            copy_job(job, options, cancel, advance)
            if job.state == FAILED and not os.path.exists(job.source.parent):
                gone = _missing_root(job.source)
        done[0] = before + job.size * weight  # a failed or skipped job counts as handled
        report()
        if job.state == COPIED:
            summary.copied += 1
            summary.bytes_copied += job.size
        elif job.state == SKIPPED:
            summary.skipped += 1
        elif job.state == CANCELLED:
            summary.cancelled += 1
        else:
            summary.failed += 1
            summary.errors.append(f"{job.source}: {job.message}")
        if on_job:
            on_job(index, job)
    summary.seconds = time.monotonic() - started
    return summary


def _missing_root(path: Path) -> Path:
    """Topmost folder of path that does not exist any more."""
    missing = path.parent
    for parent in path.parents:
        if os.path.exists(parent):
            break
        missing = parent
    return missing


def _is_below(path: Path, folder: Path) -> bool:
    try:
        path.relative_to(folder)
        return True
    except ValueError:
        return False
