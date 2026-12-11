"""Command-line interface for enex-audit."""

from __future__ import annotations

import argparse
import json
import sys
from collections import defaultdict
from pathlib import Path

from enex_audit import __version__
from enex_audit.parser import discover_enex_files
from enex_audit.rules import AuditReport, VALID_TARGETS, format_bytes, run_audit
from enex_audit.splitter import split_enex
from enex_audit.tasks import extract_tasks, render_tasks_csv, render_tasks_markdown


def _print_text_report(report: AuditReport, max_samples: int = 5) -> None:
    print(
        f"enex-audit v{__version__} — Scanned {report.files_scanned} file(s) "
        f"({format_bytes(report.total_bytes)})"
    )
    print(
        f"Notes: {report.total_notes:,} | Attachments: {report.total_attachments:,} | "
        f"Tasks: {report.total_tasks:,} | Encrypted notes: {report.encrypted_notes:,}"
    )
    print()

    if not report.issues:
        print("No integrity or migration issues detected.")
        print("Status: Ready (0 errors, 0 warnings)")
        return

    grouped: dict[tuple[str, str], list] = defaultdict(list)
    for issue in report.issues:
        grouped[(issue.severity, issue.code)].append(issue)

    severity_order = {"error": 0, "warning": 1, "info": 2}
    for (severity, code), items in sorted(
        grouped.items(), key=lambda kv: (severity_order.get(kv[0][0], 9), kv[0][1])
    ):
        tag = f"[{severity.upper()}]".ljust(9)
        print(f"{tag} {code} ({len(items)} item(s))")
        for item in items[:max_samples]:
            print(f'  - "{item.note_title}" ({item.notebook_name}): {item.detail}')
        if len(items) > max_samples:
            print(f"  ... and {len(items) - max_samples} more")
        print(f"  Tip: {items[0].recommendation}")
        print()

    print(
        f"Status: {report.status} "
        f"({report.error_count} error(s), {report.warning_count} warning(s), {report.info_count} info)"
    )


def _cmd_check(args: argparse.Namespace) -> int:
    files = discover_enex_files([Path(p) for p in args.paths])
    if not files:
        print("Error: No .enex files found in the specified path(s).", file=sys.stderr)
        return 2

    report = run_audit(files, target=args.target)
    if args.format == "json":
        payload = json.dumps(report.to_dict(), indent=2, ensure_ascii=False)
        if args.output:
            Path(args.output).write_text(payload + "\n", encoding="utf-8")
            print(f"Wrote JSON report to {args.output}")
        else:
            print(payload)
    else:
        _print_text_report(report, max_samples=args.max_samples)
        if args.output:
            Path(args.output).write_text(
                json.dumps(report.to_dict(), indent=2, ensure_ascii=False) + "\n",
                encoding="utf-8",
            )

    if args.strict and (report.error_count > 0 or report.warning_count > 0):
        return 1
    if report.error_count > 0:
        return 1
    return 0


def _cmd_split(args: argparse.Namespace) -> int:
    source = Path(args.file)
    if not source.is_file():
        print(f"Error: File not found: {source}", file=sys.stderr)
        return 2
    if args.max_notes is None and args.max_mb is None:
        print("Error: Provide --max-notes and/or --max-mb.", file=sys.stderr)
        return 2

    outputs = split_enex(
        source,
        Path(args.out),
        max_notes=args.max_notes,
        max_mb=args.max_mb,
    )
    print(f"Split {source.name} into {len(outputs)} file(s) in {args.out}:")
    for out in outputs:
        print(f"  - {out.file_path.name}: {out.note_count} note(s), {format_bytes(out.byte_size)}")
    return 0


def _cmd_extract_tasks(args: argparse.Namespace) -> int:
    files = discover_enex_files([Path(p) for p in args.paths])
    if not files:
        print("Error: No .enex files found in the specified path(s).", file=sys.stderr)
        return 2

    rows = extract_tasks(files)
    rendered = render_tasks_csv(rows) if args.format == "csv" else render_tasks_markdown(rows)
    if args.out:
        out_path = Path(args.out)
        out_path.parent.mkdir(parents=True, exist_ok=True)
        out_path.write_text(rendered, encoding="utf-8")
        print(f"Extracted {len(rows)} task(s) to {out_path}")
    else:
        print(rendered, end="")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="enex-audit",
        description="Streaming zero-dependency CLI to verify, pre-check, split, and extract tasks from Evernote .enex backups.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    p_check = sub.add_parser("check", help="Audit .enex archive integrity and destination-app compatibility")
    p_check.add_argument("paths", nargs="+", help="One or more .enex files or directories")
    p_check.add_argument("--target", choices=VALID_TARGETS, default="all", help="Destination app profile (default: all)")
    p_check.add_argument("--format", choices=("text", "json"), default="text", help="Output format (default: text)")
    p_check.add_argument("--output", "-o", help="Optional path to write JSON report")
    p_check.add_argument("--max-samples", type=int, default=5, help="Max sample notes per issue code in text output")
    p_check.add_argument("--strict", action="store_true", help="Exit with code 1 on warnings as well as errors")
    p_check.set_defaults(func=_cmd_check)

    p_split = sub.add_parser("split", help="Losslessly split an oversized .enex file by note count or MB size")
    p_split.add_argument("file", help="Path to source .enex file")
    p_split.add_argument("--max-notes", type=int, default=None, help="Maximum notes per output .enex file")
    p_split.add_argument("--max-mb", type=float, default=None, help="Maximum megabytes per output .enex file")
    p_split.add_argument("--out", "-o", default="./split_enex", help="Output directory (default: ./split_enex)")
    p_split.set_defaults(func=_cmd_split)

    p_tasks = sub.add_parser("extract-tasks", help="Extract Evernote v10 tasks and inline checkboxes")
    p_tasks.add_argument("paths", nargs="+", help="One or more .enex files or directories")
    p_tasks.add_argument("--format", choices=("markdown", "csv"), default="markdown", help="Export format")
    p_tasks.add_argument("--out", "-o", help="Optional output file path (prints to stdout if omitted)")
    p_tasks.set_defaults(func=_cmd_extract_tasks)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return int(args.func(args))
