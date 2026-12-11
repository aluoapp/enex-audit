"""Integrity and destination-app migration compatibility audit rules for ENEX archives."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

from enex_audit.parser import FileSummary, NoteRecord, iter_enex_notes

UPNOTE_MAX_FILE_BYTES = 20 * 1024 * 1024
UPNOTE_MAX_CHARS = 300_000
UPNOTE_MAX_BATCH_NOTES = 10_000
APPLE_LARGE_ENEX_BYTES = 100 * 1024 * 1024
APPLE_SAFE_MIME_PREFIXES = (
    "image/",
    "application/pdf",
    "text/plain",
    "audio/mp4",
    "audio/mpeg",
    "video/mp4",
    "video/quicktime",
)

OBSIDIAN_INVALID_TAG_RE = re.compile(r"""[\s&@().,:;!?+=*<>|"\\^\[\]{}`~%$#']""")

VALID_TARGETS = ("all", "obsidian", "upnote", "apple-notes")


def is_obsidian_unsafe_tag(tag: str) -> bool:
    if not tag:
        return False
    if OBSIDIAN_INVALID_TAG_RE.search(tag):
        return True
    if tag.isdigit():
        return True
    return False


def format_bytes(size: int) -> str:
    units = ("B", "KB", "MB", "GB", "TB")
    val = float(size)
    for unit in units:
        if val < 1024.0 or unit == units[-1]:
            return f"{val:.1f} {unit}" if unit != "B" else f"{int(val)} B"
        val /= 1024.0
    return f"{size} B"


@dataclass
class AuditIssue:
    code: str
    severity: str  # "error" | "warning" | "info"
    target: str  # "integrity" | "obsidian" | "upnote" | "apple-notes"
    title: str
    detail: str
    note_title: str
    notebook_name: str
    recommendation: str


@dataclass
class AuditReport:
    target: str
    files_scanned: int
    total_bytes: int
    total_notes: int
    total_attachments: int
    total_tasks: int
    encrypted_notes: int
    error_count: int = 0
    warning_count: int = 0
    info_count: int = 0
    status: str = "Ready"
    issues: list[AuditIssue] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "target": self.target,
            "files_scanned": self.files_scanned,
            "total_bytes": self.total_bytes,
            "total_notes": self.total_notes,
            "total_attachments": self.total_attachments,
            "total_tasks": self.total_tasks,
            "encrypted_notes": self.encrypted_notes,
            "error_count": self.error_count,
            "warning_count": self.warning_count,
            "info_count": self.info_count,
            "status": self.status,
            "issues": [asdict(i) for i in self.issues],
        }


def run_audit(files: list[Path], target: str = "all") -> AuditReport:
    if target not in VALID_TARGETS:
        raise ValueError(f"Unsupported target {target!r}; expected one of {VALID_TARGETS}")

    def want(dest: str) -> bool:
        return target == "all" or target == dest

    issues: list[AuditIssue] = []
    summaries: list[FileSummary] = []
    title_counts: Counter[tuple[str, str]] = Counter()
    notes_seen: list[tuple[str, str]] = []

    total_notes = 0
    total_attachments = 0
    total_tasks = 0
    encrypted_notes = 0

    for file_path in files:
        file_size = file_path.stat().st_size
        summary = FileSummary(file_path=file_path, file_size=file_size)
        summaries.append(summary)

        if want("apple-notes") and file_size > APPLE_LARGE_ENEX_BYTES:
            issues.append(
                AuditIssue(
                    code="APPLE_LARGE_ENEX",
                    severity="warning",
                    target="apple-notes",
                    title="Large ENEX file (>100 MB)",
                    detail=f"{file_path.name} is {format_bytes(file_size)}. Oversized single ENEX files are harder to import or resume in Apple Notes.",
                    note_title="(File level)",
                    notebook_name=file_path.name,
                    recommendation="Split with `enex-audit split --max-mb 100` before importing on Mac.",
                )
            )

        for note in iter_enex_notes(file_path, summary):
            total_notes += 1
            total_attachments += len(note.resources)
            total_tasks += len(note.tasks)
            if note.has_encrypted_block:
                encrypted_notes += 1

            dup_key = (note.notebook_name.lower(), note.title.strip().lower())
            title_counts[dup_key] += 1
            notes_seen.append((note.notebook_name, note.title))

            _audit_single_note(note, target=target, want=want, issues=issues)

        if summary.xml_error:
            issues.append(
                AuditIssue(
                    code="INVALID_XML",
                    severity="error",
                    target="integrity",
                    title="Malformed or truncated ENEX XML",
                    detail=f"{file_path.name}: {summary.xml_error}",
                    note_title="(File level)",
                    notebook_name=file_path.name,
                    recommendation="Re-export this notebook from Evernote; the .enex XML appears corrupted or cut off.",
                )
            )

    if want("upnote") and total_notes > UPNOTE_MAX_BATCH_NOTES:
        issues.append(
            AuditIssue(
                code="UPNOTE_BATCH_10K",
                severity="warning",
                target="upnote",
                title="Batch exceeds 10,000 notes",
                detail=f"Scanned {total_notes:,} notes. UpNote recommends importing fewer than 10,000 notes at a time.",
                note_title="(Entire Batch)",
                notebook_name="All files",
                recommendation="Split large notebooks with `enex-audit split --max-notes 5000` before importing.",
            )
        )

    if want("obsidian"):
        reported_dups: set[tuple[str, str]] = set()
        for notebook_name, title in notes_seen:
            key = (notebook_name.lower(), title.strip().lower())
            if title_counts[key] > 1 and key not in reported_dups:
                reported_dups.add(key)
                issues.append(
                    AuditIssue(
                        code="OBSIDIAN_DUPLICATE_TITLE",
                        severity="warning",
                        target="obsidian",
                        title="Duplicate note title in same notebook",
                        detail=f'"{title}" appears {title_counts[key]} times in "{notebook_name}". Duplicate titles can collide as Markdown filenames.',
                        note_title=title,
                        notebook_name=notebook_name,
                        recommendation="Use an exporter that appends unique suffixes/GUIDs to colliding filenames.",
                    )
                )

    error_count = sum(1 for i in issues if i.severity == "error")
    warning_count = sum(1 for i in issues if i.severity == "warning")
    info_count = sum(1 for i in issues if i.severity == "info")
    status = "Action Required" if error_count else ("Review Warnings" if warning_count else "Ready")

    return AuditReport(
        target=target,
        files_scanned=len(summaries),
        total_bytes=sum(s.file_size for s in summaries),
        total_notes=total_notes,
        total_attachments=total_attachments,
        total_tasks=total_tasks,
        encrypted_notes=encrypted_notes,
        error_count=error_count,
        warning_count=warning_count,
        info_count=info_count,
        status=status,
        issues=issues,
    )


def _audit_single_note(
    note: NoteRecord,
    *,
    target: str,
    want: Any,
    issues: list[AuditIssue],
) -> None:
    if note.missing_media_hashes:
        issues.append(
            AuditIssue(
                code="MISSING_MEDIA",
                severity="error",
                target="integrity",
                title="Missing embedded attachment data",
                detail=f"Note references {len(note.missing_media_hashes)} <en-media> hash(es) with no matching <resource> payload.",
                note_title=note.title,
                notebook_name=note.notebook_name,
                recommendation="Re-sync or re-export this note from Evernote while the source account is still accessible.",
            )
        )

    for res in note.resources:
        if res.decode_error:
            issues.append(
                AuditIssue(
                    code="INVALID_XML",
                    severity="error",
                    target="integrity",
                    title="Corrupted Base64 resource payload",
                    detail=f"Attachment {res.file_name} ({res.mime}) could not be Base64-decoded cleanly.",
                    note_title=note.title,
                    notebook_name=note.notebook_name,
                    recommendation="Re-export this note from Evernote and re-verify.",
                )
            )

    if note.plain_text_length == 0 and not note.resources and not note.has_encrypted_block:
        issues.append(
            AuditIssue(
                code="EMPTY_NOTE",
                severity="info",
                target="integrity",
                title="Empty note body and no attachments",
                detail="Note contains no plain text and no embedded resources.",
                note_title=note.title,
                notebook_name=note.notebook_name,
                recommendation="Verify whether this note was intentionally blank or incomplete in Evernote.",
            )
        )

    if want("upnote"):
        for res in note.resources:
            if res.byte_size > UPNOTE_MAX_FILE_BYTES:
                issues.append(
                    AuditIssue(
                        code="UPNOTE_FILE_20MB",
                        severity="error",
                        target="upnote",
                        title="Attachment exceeds UpNote 20 MB limit",
                        detail=f"{res.file_name} is {format_bytes(res.byte_size)} (UpNote limit: 20 MB).",
                        note_title=note.title,
                        notebook_name=note.notebook_name,
                        recommendation="Extract or compress the attachment locally before importing into UpNote.",
                    )
                )
        if note.content_char_length > UPNOTE_MAX_CHARS:
            issues.append(
                AuditIssue(
                    code="UPNOTE_LONG_NOTE",
                    severity="error",
                    target="upnote",
                    title="Note exceeds UpNote 300,000-character limit",
                    detail=f"Content XML length is {note.content_char_length:,} characters (UpNote limit: 300,000).",
                    note_title=note.title,
                    notebook_name=note.notebook_name,
                    recommendation="Split this long note or keep a separate readable HTML archive.",
                )
            )

    if want("obsidian"):
        bad_tags = [t for t in note.tags if is_obsidian_unsafe_tag(t)]
        if bad_tags:
            sample = ", ".join(bad_tags[:5]) + ("..." if len(bad_tags) > 5 else "")
            issues.append(
                AuditIssue(
                    code="OBSIDIAN_UNSAFE_TAGS",
                    severity="warning",
                    target="obsidian",
                    title=f"{len(bad_tags)} Obsidian-incompatible tag(s)",
                    detail=f"Tags with spaces, punctuation, or pure numbers: {sample}",
                    note_title=note.title,
                    notebook_name=note.notebook_name,
                    recommendation="Sanitize tags before importing so Obsidian parses #tags cleanly.",
                )
            )
        if note.has_table:
            issues.append(
                AuditIssue(
                    code="OBSIDIAN_HTML_TABLE",
                    severity="info",
                    target="obsidian",
                    title="Note contains HTML table(s)",
                    detail="Evernote tables with merged cells or complex formatting often flatten during Markdown conversion.",
                    note_title=note.title,
                    notebook_name=note.notebook_name,
                    recommendation="Spot-check table layout after importing and keep an HTML archive copy.",
                )
            )

    if note.internal_link_count > 0:
        issues.append(
            AuditIssue(
                code="INTERNAL_EVERNOTE_LINKS",
                severity="warning",
                target="obsidian" if target == "all" else target,
                title=f"{note.internal_link_count} internal Evernote link(s)",
                detail="Links pointing to evernote:/// or evernote.com/shard/ will continue opening Evernote instead of migrated notes.",
                note_title=note.title,
                notebook_name=note.notebook_name,
                recommendation="Record critical linked notes and plan manual relinking in your new app.",
            )
        )

    if note.has_encrypted_block:
        issues.append(
            AuditIssue(
                code="ENCRYPTED_BLOCK",
                severity="warning",
                target="apple-notes" if target == "all" else target,
                title="Contains <en-crypt> encrypted text",
                detail="Destination apps cannot automatically decrypt Evernote passphrase-protected blocks.",
                note_title=note.title,
                notebook_name=note.notebook_name,
                recommendation="Decrypt inside Evernote before migrating or retain a recovery copy.",
            )
        )

    if want("apple-notes"):
        v10_tasks = [t for t in note.tasks if t.source == "evernote-task"]
        if v10_tasks:
            issues.append(
                AuditIssue(
                    code="APPLE_TASKS_METADATA",
                    severity="info",
                    target="apple-notes",
                    title=f"{len(v10_tasks)} Evernote v10 task(s)",
                    detail="Apple Notes ENEX import does not recreate Evernote task due dates or reminders.",
                    note_title=note.title,
                    notebook_name=note.notebook_name,
                    recommendation="Run `enex-audit extract-tasks` to export tasks to CSV or Markdown first.",
                )
            )
        risky_res = [
            r
            for r in note.resources
            if not any(r.mime.lower().startswith(prefix) for prefix in APPLE_SAFE_MIME_PREFIXES)
        ]
        if risky_res:
            sample = ", ".join(f"{r.file_name} ({r.mime})" for r in risky_res[:3])
            issues.append(
                AuditIssue(
                    code="APPLE_RISKY_ATTACHMENTS",
                    severity="warning",
                    target="apple-notes",
                    title=f"{len(risky_res)} attachment(s) may be skipped by Apple Notes",
                    detail=f"Files such as {sample} should be tested in a sample Apple Notes import.",
                    note_title=note.title,
                    notebook_name=note.notebook_name,
                    recommendation="Keep a local extracted copy of attachments and verify after Mac Notes import.",
                )
            )
