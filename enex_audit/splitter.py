"""Lossless byte-preserving ENEX splitter by note count or maximum megabytes."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Iterator

NOTE_START = b"<note>"
NOTE_START_PREFIX = b"<note "
NOTE_END = b"</note>"
ENEX_FOOTER = b"\n</en-export>\n"
CHUNK_SIZE = 2 * 1024 * 1024


def build_enex_header() -> bytes:
    now = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    return (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">\n'
        f'<en-export export-date="{now}" application="enex-audit" version="0.1.0">\n'
    ).encode("utf-8")


@dataclass
class SplitOutput:
    file_path: Path
    note_count: int
    byte_size: int


def _find_note_start(buf: bytes, start: int) -> int:
    idx1 = buf.find(NOTE_START, start)
    idx2 = buf.find(NOTE_START_PREFIX, start)
    if idx1 == -1:
        return idx2
    if idx2 == -1:
        return idx1
    return min(idx1, idx2)


def iter_raw_note_blocks(file_path: Path) -> Iterator[bytes]:
    """Yield raw <note>...</note> byte blocks without decoding XML or Base64 payloads."""
    buf = b""
    in_note = False
    note_chunks: list[bytes] = []

    with file_path.open("rb") as fh:
        while True:
            chunk = fh.read(CHUNK_SIZE)
            if not chunk:
                break
            buf += chunk

            while True:
                if not in_note:
                    start_idx = _find_note_start(buf, 0)
                    if start_idx == -1:
                        # Keep trailing 8 bytes in case <note> spans chunk boundary
                        buf = buf[-8:]
                        break
                    buf = buf[start_idx:]
                    in_note = True
                    note_chunks = []

                end_idx = buf.find(NOTE_END)
                if end_idx == -1:
                    if len(buf) > 16:
                        note_chunks.append(buf[:-16])
                        buf = buf[-16:]
                    break

                end_pos = end_idx + len(NOTE_END)
                note_chunks.append(buf[:end_pos])
                yield b"".join(note_chunks)
                buf = buf[end_pos:]
                in_note = False
                note_chunks = []


def split_enex(
    source_file: Path,
    out_dir: Path,
    *,
    max_notes: int | None = None,
    max_mb: float | None = None,
) -> list[SplitOutput]:
    if not max_notes and not max_mb:
        raise ValueError("Specify at least one of max_notes or max_mb.")
    if max_notes is not None and max_notes < 1:
        raise ValueError("max_notes must be >= 1.")
    if max_mb is not None and max_mb <= 0:
        raise ValueError("max_mb must be > 0.")

    out_dir.mkdir(parents=True, exist_ok=True)
    header = build_enex_header()
    max_bytes = int(max_mb * 1024 * 1024) if max_mb is not None else None
    base_name = source_file.stem

    outputs: list[SplitOutput] = []
    part_num = 0
    current_fh = None
    current_path: Path | None = None
    current_notes = 0
    current_bytes = 0

    def open_next_part() -> None:
        nonlocal part_num, current_fh, current_path, current_notes, current_bytes
        part_num += 1
        current_path = out_dir / f"{base_name}_part-{part_num:03d}.enex"
        current_fh = current_path.open("wb")
        current_fh.write(header)
        current_notes = 0
        current_bytes = len(header)

    def close_current_part() -> None:
        nonlocal current_fh, current_path, current_notes, current_bytes
        if current_fh is not None and current_path is not None:
            current_fh.write(ENEX_FOOTER)
            current_fh.close()
            outputs.append(
                SplitOutput(
                    file_path=current_path,
                    note_count=current_notes,
                    byte_size=current_bytes + len(ENEX_FOOTER),
                )
            )
            current_fh = None
            current_path = None
            current_notes = 0
            current_bytes = 0

    try:
        for block in iter_raw_note_blocks(source_file):
            block_size = len(block) + 1  # trailing newline
            exceeds_count = max_notes is not None and current_notes >= max_notes
            exceeds_size = (
                max_bytes is not None
                and current_notes > 0
                and (current_bytes + block_size + len(ENEX_FOOTER)) > max_bytes
            )
            if current_fh is None or exceeds_count or exceeds_size:
                close_current_part()
                open_next_part()

            assert current_fh is not None
            current_fh.write(block)
            current_fh.write(b"\n")
            current_notes += 1
            current_bytes += block_size
    finally:
        close_current_part()

    return outputs
