"""Streaming ENEX XML parser using Python's standard library."""

from __future__ import annotations

import base64
import binascii
import hashlib
import html
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

_EN_MEDIA_RE = re.compile(r"<en-media\b([^>]*)/?>", re.IGNORECASE)
_HASH_ATTR_RE = re.compile(r"""\bhash\s*=\s*["']([0-9a-fA-F]{32})["']""", re.IGNORECASE)
_EN_CRYPT_RE = re.compile(r"<en-crypt\b", re.IGNORECASE)
_TABLE_RE = re.compile(r"<table\b", re.IGNORECASE)
_INTERNAL_LINK_RE = re.compile(
    r"""(?:evernote:///view/|https?://(?:www\.)?evernote\.com/shard/)""",
    re.IGNORECASE,
)
_EN_TODO_RE = re.compile(
    r"""<en-todo\b([^>]*)/?>\s*([^<\r\n]*)""",
    re.IGNORECASE,
)
_CHECKED_ATTR_RE = re.compile(r"""\bchecked\s*=\s*["']true["']""", re.IGNORECASE)
_TAG_STRIP_RE = re.compile(r"<[^>]+>")


@dataclass
class ResourceInfo:
    file_name: str
    mime: str
    byte_size: int
    md5_hex: str
    decode_error: bool = False


@dataclass
class TaskInfo:
    source: str  # "evernote-task" | "en-todo"
    text: str
    status: str  # "open" | "completed"
    due_date: str = ""
    flagged: bool = False


@dataclass
class NoteRecord:
    file_path: Path
    notebook_name: str
    title: str
    created: str
    updated: str
    tags: list[str] = field(default_factory=list)
    resources: list[ResourceInfo] = field(default_factory=list)
    referenced_media_hashes: set[str] = field(default_factory=set)
    missing_media_hashes: list[str] = field(default_factory=list)
    tasks: list[TaskInfo] = field(default_factory=list)
    content_char_length: int = 0
    plain_text_length: int = 0
    has_encrypted_block: bool = False
    has_table: bool = False
    internal_link_count: int = 0


@dataclass
class FileSummary:
    file_path: Path
    file_size: int
    note_count: int = 0
    attachment_count: int = 0
    xml_error: str | None = None


def _text(elem: ET.Element | None) -> str:
    if elem is None or elem.text is None:
        return ""
    return elem.text.strip()


def _parse_resource(res_elem: ET.Element, index: int) -> ResourceInfo:
    mime = _text(res_elem.find("mime")) or "application/octet-stream"
    attrs = res_elem.find("resource-attributes")
    file_name = _text(attrs.find("file-name")) if attrs is not None else ""
    if not file_name:
        ext = mime.split("/", 1)[-1].split(";")[0].strip() if "/" in mime else "bin"
        ext = re.sub(r"[^a-zA-Z0-9]+", "", ext) or "bin"
        file_name = f"attachment-{index + 1}.{ext}"

    data_elem = res_elem.find("data")
    raw_b64 = "".join(data_elem.itertext()).strip() if data_elem is not None else ""
    if not raw_b64:
        return ResourceInfo(
            file_name=file_name,
            mime=mime,
            byte_size=0,
            md5_hex="",
            decode_error=False,
        )

    cleaned_b64 = re.sub(r"\s+", "", raw_b64)
    try:
        raw_bytes = base64.b64decode(cleaned_b64, validate=False)
        md5_hex = hashlib.md5(raw_bytes).hexdigest().lower()
        return ResourceInfo(
            file_name=file_name,
            mime=mime,
            byte_size=len(raw_bytes),
            md5_hex=md5_hex,
            decode_error=False,
        )
    except (binascii.Error, ValueError):
        return ResourceInfo(
            file_name=file_name,
            mime=mime,
            byte_size=0,
            md5_hex="",
            decode_error=True,
        )


def _parse_evernote_tasks(note_elem: ET.Element) -> list[TaskInfo]:
    tasks: list[TaskInfo] = []
    for task_elem in note_elem.findall("task"):
        title = _text(task_elem.find("title"))
        if not title:
            continue
        status_raw = _text(task_elem.find("taskStatus")).lower()
        status = "completed" if status_raw in {"completed", "done"} else "open"
        due_date = _text(task_elem.find("dueDate"))
        flagged = _text(task_elem.find("taskFlag")).lower() in {"true", "1", "yes"}
        tasks.append(
            TaskInfo(
                source="evernote-task",
                text=title,
                status=status,
                due_date=due_date,
                flagged=flagged,
            )
        )
    return tasks


def _parse_inline_todos(content_xml: str) -> list[TaskInfo]:
    todos: list[TaskInfo] = []
    for match in _EN_TODO_RE.finditer(content_xml):
        attrs = match.group(1) or ""
        label = html.unescape((match.group(2) or "").strip())
        checked = bool(_CHECKED_ATTR_RE.search(attrs))
        todos.append(
            TaskInfo(
                source="en-todo",
                text=label or "(untitled checkbox)",
                status="completed" if checked else "open",
            )
        )
    return todos


def _parse_note_element(note_elem: ET.Element, file_path: Path) -> NoteRecord:
    title = _text(note_elem.find("title")) or "(Untitled)"
    created = _text(note_elem.find("created"))
    updated = _text(note_elem.find("updated"))
    tags = [_text(t) for t in note_elem.findall("tag") if _text(t)]

    content_elem = note_elem.find("content")
    content_xml = "".join(content_elem.itertext()) if content_elem is not None else ""

    referenced_hashes: set[str] = set()
    for media_match in _EN_MEDIA_RE.finditer(content_xml):
        hash_match = _HASH_ATTR_RE.search(media_match.group(1) or "")
        if hash_match:
            referenced_hashes.add(hash_match.group(1).lower())

    resources: list[ResourceInfo] = []
    resource_hashes: set[str] = set()
    for idx, res_elem in enumerate(note_elem.findall("resource")):
        res = _parse_resource(res_elem, idx)
        resources.append(res)
        if res.md5_hex:
            resource_hashes.add(res.md5_hex)

    missing_hashes = sorted(referenced_hashes - resource_hashes)
    plain_text = html.unescape(_TAG_STRIP_RE.sub(" ", content_xml))
    plain_text = re.sub(r"\s+", " ", plain_text).strip()

    tasks = _parse_evernote_tasks(note_elem) + _parse_inline_todos(content_xml)

    return NoteRecord(
        file_path=file_path,
        notebook_name=file_path.stem,
        title=title,
        created=created,
        updated=updated,
        tags=tags,
        resources=resources,
        referenced_media_hashes=referenced_hashes,
        missing_media_hashes=missing_hashes,
        tasks=tasks,
        content_char_length=len(content_xml),
        plain_text_length=len(plain_text),
        has_encrypted_block=bool(_EN_CRYPT_RE.search(content_xml)),
        has_table=bool(_TABLE_RE.search(content_xml)),
        internal_link_count=len(_INTERNAL_LINK_RE.findall(content_xml)),
    )


def discover_enex_files(paths: list[Path]) -> list[Path]:
    found: list[Path] = []
    seen: set[Path] = set()
    for raw_path in paths:
        if raw_path.is_dir():
            candidates = sorted(raw_path.rglob("*.enex"))
        else:
            candidates = [raw_path]
        for candidate in candidates:
            resolved = candidate.resolve()
            if resolved not in seen and candidate.is_file():
                seen.add(resolved)
                found.append(candidate)
    return found


def iter_enex_notes(file_path: Path, summary: FileSummary) -> Iterator[NoteRecord]:
    """Stream <note> elements from an .enex file, clearing processed nodes to keep memory low."""
    try:
        context = ET.iterparse(str(file_path), events=("end",))
        for _event, elem in context:
            if elem.tag == "note":
                note = _parse_note_element(elem, file_path)
                summary.note_count += 1
                summary.attachment_count += len(note.resources)
                elem.clear()
                yield note
            elif elem.tag == "en-export":
                elem.clear()
    except ET.ParseError as exc:
        summary.xml_error = str(exc)
