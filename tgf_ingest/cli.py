"""Command line: `ingest-tool` opens the window, `ingest-tool copy …` works without one."""
from __future__ import annotations

import argparse
import sys
import threading

from . import __version__
from .core import COPIED, FAILED, SKIPPED, Options, Rule, plan, run
from .drives import list_drives
from .i18n import human_size, human_time


def parse_rule(text: str) -> Rule:
    """'.mp4,.mov=D:/Footage/{date}' -> Rule"""
    extensions, separator, target = text.partition("=")
    rule = Rule(Rule.parse_extensions(extensions), target.strip())
    if not separator or rule.problems():
        raise argparse.ArgumentTypeError(
            f"not a rule: {text!r} (expected EXTENSIONS=TARGET, for example \".mp4,.mov=D:/Footage/{{date}}\")")
    return rule


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="ingest-tool", description="Copies footage from cards and drives into your folders, verified.")
    parser.add_argument("--version", action="version", version=f"ingest-tool {__version__}")
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("gui", help="open the window (default)")
    sub.add_parser("drives", help="list connected drives")
    sub.add_parser("selftest", help="build the window without showing it (checks a packaged copy)")
    copy = sub.add_parser("copy", help="ingest a drive or folder without the window")
    copy.add_argument("source", help="drive or folder to ingest")
    copy.add_argument("--rule", action="append", type=parse_rule, required=True, metavar="EXTENSIONS=TARGET",
                      help="may be given several times; the first matching rule wins, * takes everything else")
    copy.add_argument("--no-verify", action="store_true", help="do not read the copies back")
    copy.add_argument("--keep-structure", action="store_true", help="recreate the sub-folders of the source")
    copy.add_argument("--delete-source", action="store_true", help="delete each source file after its verified copy")
    copy.add_argument("--dry-run", action="store_true", help="only show what would be copied")
    return parser


def command_copy(args, out=None) -> int:
    out = out or sys.stdout
    options = Options(verify=not args.no_verify, keep_structure=args.keep_structure, delete_source=args.delete_source)
    if options.delete_source and not options.verify:
        print("--delete-source needs verification; remove --no-verify", file=sys.stderr)
        return 2
    jobs = plan(args.source, args.rule, options)
    total = sum(job.size for job in jobs)
    print(f"{len(jobs)} files, {human_size(total)}", file=out)
    if args.dry_run:
        for job in jobs:
            print(f"{job.source} -> {job.target}", file=out)
        return 0

    def on_job(_index, job):
        if job.state in (COPIED, SKIPPED, FAILED):
            where = job.final_target or job.target
            print(f"{job.state:8} {job.source} -> {where}" + (f"  ({job.message})" if job.message else ""), file=out)

    summary = run(jobs, options, threading.Event(), on_job)
    print(f"copied {summary.copied}, already there {summary.skipped}, failed {summary.failed} · "
          f"{human_size(summary.bytes_copied)} in {human_time(summary.seconds)}", file=out)
    return 0 if summary.ok else 1


def main(argv=None) -> int:
    if sys.stdout is None or sys.stderr is None:     # windowed build on Windows: no console attached
        import os
        sys.stdout = sys.stdout or open(os.devnull, "w", encoding="utf-8")
        sys.stderr = sys.stderr or open(os.devnull, "w", encoding="utf-8")
    args = build_parser().parse_args(argv)
    if args.command == "copy":
        return command_copy(args)
    if args.command == "drives":
        for drive in list_drives():
            kind = "removable" if drive.removable else "fixed"
            print(f"{drive.path}\t{drive.label}\t{kind}\t{human_size(drive.free)} free of {human_size(drive.total)}")
        return 0
    from . import gui                   # imported late: the command line works without Qt
    return gui.selftest() if args.command == "selftest" else gui.main()


if __name__ == "__main__":
    sys.exit(main())
