"""The promises of the copy engine, each checked on real files in a temporary folder."""
from __future__ import annotations

import os
import threading
import time
from pathlib import Path

import pytest

from tgf_ingest import core
from tgf_ingest.core import CANCELLED, COPIED, FAILED, SKIPPED, Job, Options, Rule, copy_job, plan, run


def write(path: Path, data: bytes = b"data", mtime: float | None = None) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data)
    if mtime is not None:
        os.utime(path, (mtime, mtime))
    return path


def leftovers(folder: Path) -> list:
    return [p.name for p in folder.rglob("*.part")]


JAN_2 = time.mktime((2026, 1, 2, 12, 0, 0, 0, 0, -1))


# -- rules ------------------------------------------------------------------------
def test_extensions_are_normalised():
    assert Rule.parse_extensions(".MP4, mov;*.mxf  wav") == (".mp4", ".mov", ".mxf", ".wav")
    assert Rule.parse_extensions("*") == ("*",)
    assert Rule.parse_extensions(" , ;") == ()


def test_rule_matching_and_problems():
    rule = Rule((".mp4", ".mov"), "x")
    assert rule.matches("CLIP.MP4") and rule.matches("a.b.mov") and not rule.matches("clip.jpg") and not rule.matches("mp4")
    assert Rule(("*",), "x").matches("anything") and Rule(("*",), "x").matches("no_extension")
    assert Rule((), "x").problems() == ["no_extension"]
    assert Rule((".a",), "  ").problems() == ["no_target"]
    assert Rule((".a",), "D:/x/{nope}").problems() == ["bad_token"]
    assert Rule((".a",), "D:/x/{date}/{label}").problems() == []


# -- planning -----------------------------------------------------------------------
def test_plan_first_rule_wins_and_tokens(tmp_path):
    card = tmp_path / "CARD"
    write(card / "DCIM" / "100" / "C0001.MP4", b"v", JAN_2)
    write(card / "DCIM" / "100" / "C0001.XML", b"x", JAN_2)
    write(card / "notes.txt", b"t", JAN_2)
    rules = [Rule((".mp4",), str(tmp_path / "video" / "{date}" / "{label}")),
             Rule((".xml", ".mp4"), str(tmp_path / "meta" / "{year}" / "{month}" / "{day}" / "{ext}"))]
    jobs = {job.source.name: job for job in plan(card, rules, Options(), label="A7S")}
    assert set(jobs) == {"C0001.MP4", "C0001.XML"}                       # notes.txt matches no rule
    assert jobs["C0001.MP4"].target == tmp_path / "video" / "2026-01-02" / "A7S" / "C0001.MP4"
    assert jobs["C0001.XML"].target == tmp_path / "meta" / "2026" / "01" / "02" / "xml" / "C0001.XML"


def test_plan_catch_all_keep_structure_and_skips(tmp_path):
    card = tmp_path / "card"
    write(card / "a" / "b" / "clip.mov")
    write(card / "System Volume Information" / "x.dat")
    write(card / ".Trashes" / "old.mov")
    write(card / "._clip.mov")
    write(card / ".DS_Store")
    write(card / "unfinished.mov.part")
    target = tmp_path / "out"
    jobs = plan(card, [Rule(("*",), str(target))], Options(keep_structure=True))
    assert [job.target for job in jobs] == [target / "a" / "b" / "clip.mov"]
    flat = plan(card, [Rule(("*",), str(target))], Options())
    assert [job.target for job in flat] == [target / "clip.mov"]


def test_plan_ignores_incomplete_rules_and_own_target(tmp_path):
    drive = tmp_path / "drive"
    write(drive / "new.mp4", b"n", JAN_2)
    write(drive / "archive" / "2026-01-02" / "old.mp4", b"o", JAN_2)     # copied there by an earlier run
    rules = [Rule((), "x"), Rule((".mp4",), ""), Rule((".mp4",), str(drive / "archive" / "{date}"))]
    for options in (Options(), Options(keep_structure=True)):
        jobs = plan(drive, rules, options)
        assert [job.source.name for job in jobs] == ["new.mp4"], "the archive inside the source must not be ingested again"


def test_plan_target_above_or_at_the_source(tmp_path):
    source = tmp_path / "import"
    write(source / "DCIM" / "clip.mov")
    write(source / "top.mov")

    def targets(target, options=Options()):
        return sorted(str(job.target.relative_to(tmp_path)).replace(os.sep, "/")
                      for job in plan(source, [Rule((".mov",), str(target))], options))

    assert targets(tmp_path) == ["clip.mov", "top.mov"], "the target may be the parent of the source"
    assert targets(tmp_path, Options(keep_structure=True)) == ["DCIM/clip.mov", "top.mov"]
    assert targets(source) == ["import/clip.mov"], "flattening into the source folder; top.mov is already there"
    assert targets(source, Options(keep_structure=True)) == [], "every file is already where it would go"


@pytest.mark.skipif(os.name == "nt", reason="symbolic links need extra rights on Windows")
def test_plan_does_not_follow_links(tmp_path):
    card = tmp_path / "card"
    write(card / "real.mov")
    os.symlink(card, card / "loop")
    os.symlink(card / "real.mov", card / "link.mov")
    assert [j.source.name for j in plan(card, [Rule(("*",), str(tmp_path / "out"))], Options())] == ["real.mov"]


# -- copying ---------------------------------------------------------------------------
def test_copy_keeps_content_and_time(tmp_path):
    source = write(tmp_path / "card" / "ünïcode ✓.mov", os.urandom(300_000), JAN_2)
    job = copy_job(Job(source, tmp_path / "out" / "deep" / source.name, source.stat().st_size), Options())
    assert job.state == COPIED and job.final_target == job.target
    assert job.target.read_bytes() == source.read_bytes()
    assert abs(job.target.stat().st_mtime - JAN_2) < 2
    assert source.exists() and leftovers(tmp_path) == []


def test_identical_file_is_skipped_not_rewritten(tmp_path):
    source = write(tmp_path / "card" / "a.mov", b"same content")
    existing = write(tmp_path / "out" / "a.mov", b"same content", JAN_2)
    job = copy_job(Job(source, existing, source.stat().st_size), Options())
    assert job.state == SKIPPED and job.final_target == existing
    assert abs(existing.stat().st_mtime - JAN_2) < 2, "the existing file was touched"
    assert sorted(p.name for p in existing.parent.iterdir()) == ["a.mov"]


def test_different_file_is_never_overwritten(tmp_path):
    source = write(tmp_path / "card" / "C0001.MP4", b"second card, same name, same size!")
    existing = write(tmp_path / "out" / "C0001.MP4", b"first card, same name, same size!!")
    assert source.stat().st_size == existing.stat().st_size
    job = copy_job(Job(source, existing, source.stat().st_size), Options())
    assert job.state == COPIED and job.final_target == existing.with_name("C0001_1.MP4")
    assert existing.read_bytes() == b"first card, same name, same size!!"
    assert job.final_target.read_bytes() == source.read_bytes()
    other = write(tmp_path / "card2" / "C0001.MP4", b"third, other size")
    job = copy_job(Job(other, existing, other.stat().st_size), Options())
    assert job.final_target == existing.with_name("C0001_2.MP4")


def test_without_verify_same_size_counts_as_present(tmp_path):
    source = write(tmp_path / "card" / "a.mov", b"AAAA")
    existing = write(tmp_path / "out" / "a.mov", b"BBBB")
    assert copy_job(Job(source, existing, 4), Options(verify=False)).state == SKIPPED
    assert existing.read_bytes() == b"BBBB"


def test_corrupted_copy_is_detected_and_removed(tmp_path, monkeypatch):
    source = write(tmp_path / "card" / "a.mov", os.urandom(50_000))
    real = core.file_digest
    monkeypatch.setattr(core, "file_digest", lambda path, *a, **k: "0" * 40 if str(path).endswith(".part") else real(path, *a, **k))
    job = copy_job(Job(source, tmp_path / "out" / "a.mov", 50_000), Options())
    assert job.state == FAILED and "checksum" in job.message
    assert not (tmp_path / "out" / "a.mov").exists() and leftovers(tmp_path) == []
    assert source.exists()


def test_cancel_leaves_nothing_behind(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "CHUNK", 1000)
    source = write(tmp_path / "card" / "big.mov", os.urandom(20_000))
    cancel = threading.Event()
    seen = []

    def progress(count):
        seen.append(count)
        if len(seen) == 3:
            cancel.set()

    job = copy_job(Job(source, tmp_path / "out" / "big.mov", 20_000), Options(), cancel, progress)
    assert job.state == CANCELLED
    assert not (tmp_path / "out" / "big.mov").exists() and leftovers(tmp_path) == []


def test_full_target_is_reported_before_writing(tmp_path, monkeypatch):
    source = write(tmp_path / "card" / "a.mov", b"x" * 1000)

    class Usage:
        total, used, free = 10**9, 10**9, 100

    monkeypatch.setattr(core.shutil, "disk_usage", lambda _path: Usage)
    job = copy_job(Job(source, tmp_path / "out" / "a.mov", 1000), Options())
    assert job.state == FAILED and "not enough space" in job.message
    assert list((tmp_path / "out").iterdir()) == []


def test_missing_source_and_unwritable_target(tmp_path):
    job = copy_job(Job(tmp_path / "gone.mov", tmp_path / "out" / "gone.mov", 1), Options())
    assert job.state == FAILED and "source cannot be read" in job.message
    source = write(tmp_path / "a.mov")
    blocker = write(tmp_path / "blocker")                       # a file where a folder is needed
    job = copy_job(Job(source, blocker / "sub" / "a.mov", 4), Options())
    assert job.state == FAILED and "target folder" in job.message


def test_delete_source_only_after_verified_copy(tmp_path, monkeypatch):
    out = tmp_path / "out"
    source = write(tmp_path / "card" / "a.mov", b"footage")
    job = copy_job(Job(source, out / "a.mov", 7), Options(delete_source=True))
    assert job.state == COPIED and not source.exists() and (out / "a.mov").read_bytes() == b"footage"

    again = write(tmp_path / "card" / "a.mov", b"footage")      # same content comes back on another card
    job = copy_job(Job(again, out / "a.mov", 7), Options(delete_source=True))
    assert job.state == SKIPPED and not again.exists(), "an identical, verified copy exists: the source may go"

    unverified = write(tmp_path / "card" / "b.mov", b"footage")
    job = copy_job(Job(unverified, out / "b.mov", 7), Options(verify=False, delete_source=True))
    assert job.state == COPIED and unverified.exists(), "without verification nothing is deleted"

    broken = write(tmp_path / "card" / "c.mov", os.urandom(10_000))
    real = core.file_digest
    monkeypatch.setattr(core, "file_digest", lambda path, *a, **k: "0" * 40 if str(path).endswith(".part") else real(path, *a, **k))
    job = copy_job(Job(broken, out / "c.mov", 10_000), Options(delete_source=True))
    assert job.state == FAILED and broken.exists(), "a failed copy must never cost the source"


# -- whole runs ---------------------------------------------------------------------------
def test_run_two_cards_with_the_same_names(tmp_path):
    out = tmp_path / "out"
    rules = [Rule((".mp4",), str(out))]
    for number, payload in ((1, b"card one"), (2, b"card two")):
        write(tmp_path / f"card{number}" / "DCIM" / "C0001.MP4", payload)
    first = run(plan(tmp_path / "card1", rules, Options()), Options())
    second = run(plan(tmp_path / "card2", rules, Options()), Options())
    again = run(plan(tmp_path / "card1", rules, Options()), Options())
    assert (first.copied, second.copied, again.copied, again.skipped) == (1, 1, 0, 1)
    assert (out / "C0001.MP4").read_bytes() == b"card one" and (out / "C0001_1.MP4").read_bytes() == b"card two"
    assert sorted(p.name for p in out.iterdir()) == ["C0001.MP4", "C0001_1.MP4"]


def test_run_reports_progress_and_summary(tmp_path):
    card = tmp_path / "card"
    for index in range(5):
        write(card / f"clip{index}.mov", os.urandom(1000 * (index + 1)))
    write(tmp_path / "out" / "clip0.mov", (card / "clip0.mov").read_bytes())
    jobs = plan(card, [Rule((".mov",), str(tmp_path / "out"))], Options())
    events, ticks = [], []
    summary = run(jobs, Options(), None, lambda i, job: events.append((i, job.state)), lambda done, total: ticks.append((done, total)))
    assert (summary.copied, summary.skipped, summary.failed, summary.ok) == (4, 1, 0, True)
    assert summary.bytes_copied == 2000 + 3000 + 4000 + 5000
    assert ticks[-1] == (15000, 15000) and all(a[0] <= b[0] for a, b in zip(ticks, ticks[1:]))
    assert all(total == 15000 and 0 <= done <= total for done, total in ticks)
    assert [state for _, state in events].count(COPIED) == 4


def test_reading_back_counts_as_progress(tmp_path, monkeypatch):
    monkeypatch.setattr(core, "CHUNK", 1000)
    source = write(tmp_path / "card" / "big.mov", os.urandom(10_000))
    for options, blocks in ((Options(verify=True), 20), (Options(verify=False), 10)):
        ticks = []
        out = tmp_path / ("verified" if options.verify else "plain")
        summary = run([Job(source, out / "big.mov", 10_000)], options, None, None, lambda done, total: ticks.append(done))
        assert summary.copied == 1 and ticks[-1] == 10_000
        assert len([t for t in ticks if 0 < t]) >= blocks, "progress moves while the copy is read back"


def test_run_stops_quickly_when_the_card_is_pulled(tmp_path, monkeypatch):
    card = tmp_path / "card"
    for index in range(4):
        write(card / "DCIM" / f"clip{index}.mov", b"x" * 100)
    jobs = plan(card, [Rule((".mov",), str(tmp_path / "out"))], Options())
    real = core.copy_job
    calls = []

    def pull_card_after_first(job, *args, **kwargs):
        calls.append(job.source.name)
        result = real(job, *args, **kwargs)
        if len(calls) == 1:
            import shutil
            shutil.rmtree(card)
        return result

    monkeypatch.setattr(core, "copy_job", pull_card_after_first)
    summary = run(jobs, Options())
    assert summary.copied == 1 and summary.failed == 3 and not summary.ok
    assert len(calls) == 2, "after the first failure the rest is not tried file by file"
    assert jobs[-1].message == "source is no longer connected"
    assert leftovers(tmp_path) == []


def test_run_cancel_marks_the_rest(tmp_path):
    card = tmp_path / "card"
    for index in range(3):
        write(card / f"clip{index}.mov", b"x" * 100)
    jobs = plan(card, [Rule((".mov",), str(tmp_path / "out"))], Options())
    cancel = threading.Event()
    summary = run(jobs, Options(), cancel, lambda i, job: cancel.set() if job.state == COPIED else None)
    assert (summary.copied, summary.cancelled) == (1, 2) and not summary.ok
