"""Unit tests for enex-audit."""

from __future__ import annotations

import base64
import hashlib
import json
import tempfile
import unittest
from pathlib import Path

from enex_audit.cli import main
from enex_audit.rules import run_audit
from enex_audit.splitter import split_enex
from enex_audit.tasks import extract_tasks, render_tasks_csv, render_tasks_markdown


def _build_sample_enex() -> str:
    payload = b"hello attachment pdf bytes"
    payload_b64 = base64.b64encode(payload).decode("ascii")
    valid_hash = hashlib.md5(payload).hexdigest()
    missing_hash = "0" * 32

    return f"""<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE en-export SYSTEM "http://xml.evernote.com/pub/evernote-export4.dtd">
<en-export export-date="20261210T000000Z" application="Evernote" version="10.134.4">
  <note>
    <title>Tax Receipts</title>
    <created>20250101T100000Z</created>
    <updated>20250102T100000Z</updated>
    <tag>Project A</tag>
    <tag>2025</tag>
    <tag>clean-tag</tag>
    <content><![CDATA[<?xml version="1.0" encoding="UTF-8"?>
<en-note>
  <div>See receipt <en-media type="application/pdf" hash="{valid_hash}"/></div>
  <div>Broken ref <en-media type="image/png" hash="{missing_hash}"/></div>
  <div><a href="evernote:///view/123/s1/abc/abc/">Linked Note</a></div>
  <table><tr><td>Row</td></tr></table>
  <en-crypt hint="pw">encrypted</en-crypt>
  <div><en-todo checked="true"/> File federal return</div>
  <div><en-todo checked="false"/> Archive receipts</div>
</en-note>]]></content>
    <resource>
      <data encoding="base64">{payload_b64}</data>
      <mime>application/pdf</mime>
      <resource-attributes>
        <file-name>receipt.pdf</file-name>
      </resource-attributes>
    </resource>
    <task>
      <title>Send PDF to accountant</title>
      <taskStatus>open</taskStatus>
      <dueDate>2026-04-15</dueDate>
      <taskFlag>true</taskFlag>
    </task>
  </note>
  <note>
    <title>Tax Receipts</title>
    <created>20250201T100000Z</created>
    <updated>20250201T100000Z</updated>
    <content><![CDATA[<en-note></en-note>]]></content>
  </note>
</en-export>
"""


class EnexAuditTests(unittest.TestCase):
    def test_audit_detects_integrity_and_migration_issues(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            enex_path = Path(tmp) / "Finance.enex"
            enex_path.write_text(_build_sample_enex(), encoding="utf-8")

            report = run_audit([enex_path], target="all")
            codes = {issue.code for issue in report.issues}

            self.assertEqual(report.total_notes, 2)
            self.assertEqual(report.total_attachments, 1)
            self.assertEqual(report.total_tasks, 3)
            self.assertEqual(report.encrypted_notes, 1)
            self.assertIn("MISSING_MEDIA", codes)
            self.assertIn("OBSIDIAN_UNSAFE_TAGS", codes)
            self.assertIn("OBSIDIAN_DUPLICATE_TITLE", codes)
            self.assertIn("OBSIDIAN_HTML_TABLE", codes)
            self.assertIn("INTERNAL_EVERNOTE_LINKS", codes)
            self.assertIn("ENCRYPTED_BLOCK", codes)
            self.assertIn("APPLE_TASKS_METADATA", codes)
            self.assertIn("EMPTY_NOTE", codes)
            self.assertEqual(report.status, "Action Required")

    def test_split_enex_by_count_preserves_notes(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "Finance.enex"
            out_dir = Path(tmp) / "parts"
            src.write_text(_build_sample_enex(), encoding="utf-8")

            outputs = split_enex(src, out_dir, max_notes=1)
            self.assertEqual(len(outputs), 2)
            self.assertEqual(sum(o.note_count for o in outputs), 2)

            # Re-auditing split parts should still parse cleanly with 2 notes total
            report = run_audit([o.file_path for o in outputs], target="all")
            self.assertEqual(report.total_notes, 2)
            self.assertNotIn("INVALID_XML", {i.code for i in report.issues})

    def test_extract_tasks_csv_and_markdown(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "Finance.enex"
            src.write_text(_build_sample_enex(), encoding="utf-8")

            rows = extract_tasks([src])
            self.assertEqual(len(rows), 3)
            md = render_tasks_markdown(rows)
            self.assertIn("Send PDF to accountant", md)
            self.assertIn("- [x] File federal return", md)
            csv_out = render_tasks_csv(rows)
            self.assertIn("Evernote Task", csv_out)
            self.assertIn("2026-04-15", csv_out)

    def test_cli_json_output_and_exit_code(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            src = Path(tmp) / "Finance.enex"
            out_json = Path(tmp) / "report.json"
            src.write_text(_build_sample_enex(), encoding="utf-8")

            rc = main(["check", str(src), "--format", "json", "--output", str(out_json)])
            self.assertEqual(rc, 1)  # MISSING_MEDIA is an error
            data = json.loads(out_json.read_text(encoding="utf-8"))
            self.assertEqual(data["total_notes"], 2)
            self.assertGreaterEqual(data["error_count"], 1)


if __name__ == "__main__":
    unittest.main()
