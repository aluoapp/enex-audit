"""Extract Evernote v10 <task> items and inline <en-todo> checkboxes to CSV or Markdown."""

from __future__ import annotations

import csv
import io
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path

from enex_audit.parser import FileSummary, iter_enex_notes


@dataclass
class ExtractedTask:
    source: str
    status: str
    text: str
    due_date: str
    flagged: bool
    note_title: str
    notebook_name: str
    tags: list[str]


def extract_tasks(files: list[Path]) -> list[ExtractedTask]:
    rows: list[ExtractedTask] = []
    for file_path in files:
        summary = FileSummary(file_path=file_path, file_size=file_path.stat().st_size)
        for note in iter_enex_notes(file_path, summary):
            for task in note.tasks:
                rows.append(
                    ExtractedTask(
                        source=task.source,
                        status=task.status,
                        text=task.text,
                        due_date=task.due_date,
                        flagged=task.flagged,
                        note_title=note.title,
                        notebook_name=note.notebook_name,
                        tags=note.tags,
                    )
                )
    return rows


def render_tasks_csv(rows: list[ExtractedTask]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Status", "Type", "Task", "Due Date", "Flagged", "Note Title", "Notebook", "Tags"])
    for r in rows:
        writer.writerow(
            [
                r.status,
                "Evernote Task" if r.source == "evernote-task" else "Checkbox",
                r.text,
                r.due_date,
                "Yes" if r.flagged else "",
                r.note_title,
                r.notebook_name,
                ", ".join(r.tags),
            ]
        )
    return buf.getvalue()


def render_tasks_markdown(rows: list[ExtractedTask]) -> str:
    grouped: dict[tuple[str, str], list[ExtractedTask]] = defaultdict(list)
    for row in rows:
        grouped[(row.notebook_name, row.note_title)].append(row)

    lines = ["# Extracted Evernote Tasks & Checklists", ""]
    if not grouped:
        lines.append("_No Evernote v10 tasks or inline checkboxes found._")
        return "\n".join(lines) + "\n"

    for (notebook, note_title), items in grouped.items():
        lines.append(f"## {notebook} / {note_title}")
        lines.append("")
        for item in items:
            box = "[x]" if item.status == "completed" else "[ ]"
            due = f" *(due {item.due_date})*" if item.due_date else ""
            flag = " [flagged]" if item.flagged else ""
            lines.append(f"- {box} {item.text}{due}{flag}")
        lines.append("")
    return "\n".join(lines)
