# enex-audit

[![Python 3.9+](https://img.shields.io/badge/python-3.9%2B-blue.svg)](#installation)
[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](LICENSE)
[![Zero Dependencies](https://img.shields.io/badge/dependencies-stdlib%20only-brightgreen.svg)](#installation)

> [简体中文](README.zh-CN.md) · [日本語](README.ja.md) · [Free Browser Version (No Install)](https://evernote-backup.aluo.app/enex-migration-checker/)

A fast, streaming, zero-dependency Python CLI to **verify Evernote `.enex` archive integrity**, **catch migration blockers before importing** (Obsidian, UpNote, Apple Notes), **extract Evernote tasks**, and **split multi-GB `.enex` exports**.

---

## Why `enex-audit`?

Evernote `.enex` exports often look fine until you import them weeks later—after your subscription has already expired:

- **Silent missing attachments**: `<en-media hash="...">` references in note XML with no matching `<resource>` payload.
- **UpNote hard limits**: attachments over **20 MB**, single notes over **300,000 characters**, or batches over **10,000 notes** fail or truncate on import.
- **Obsidian tag & filename collisions**: tags containing spaces, `&`, `@`, `/`, `.`, or pure numbers break `#tag` parsing; duplicate note titles inside the same notebook overwrite files.
- **Apple Notes import quirks**: oversized single `.enex` files (>100 MB), unsupported attachment MIME types, and Evernote v10 `<task>` due dates that do not survive ENEX import.
- **Encrypted blocks & dead links**: `<en-crypt>` passphrase blocks and `evernote:///` internal note links remain locked to Evernote.

`enex-audit` parses `.enex` files incrementally using Python's standard library (`xml.etree.ElementTree.iterparse`) so you can audit multi-gigabyte exports locally with minimal memory usage.

---

## Installation

Requires Python 3.9+. Zero third-party runtime dependencies.

```bash
# Install directly from GitHub via pipx or uv
pipx install git+https://github.com/aluoapp/enex-audit.git
# or
uv tool install git+https://github.com/aluoapp/enex-audit.git
# or from a local clone
git clone https://github.com/aluoapp/enex-audit.git
cd enex-audit
pip install .
```

---

## Quick Start

### 1. Audit an `.enex` file or directory

```bash
# Run full integrity + all migration target checks
enex-audit check ./exports/

# Target a specific destination app
enex-audit check ./Work.enex --target obsidian
enex-audit check ./Work.enex --target upnote
enex-audit check ./Work.enex --target apple-notes

# Machine-readable JSON report (great for backup cron scripts)
enex-audit check ./exports/ --format json --output audit-report.json --strict
```

### 2. Split oversized `.enex` files losslessly

```bash
# Split into <= 100 MB chunks (recommended for Apple Notes or UpNote batches)
enex-audit split ./AllNotes.enex --max-mb 100 --out ./split_enex/

# Or split by note count (e.g. 500 notes per file)
enex-audit split ./AllNotes.enex --max-notes 500 --out ./split_enex/
```

### 3. Extract Evernote v10 tasks & inline checkboxes

```bash
enex-audit extract-tasks ./AllNotes.enex --format markdown --out tasks.md
enex-audit extract-tasks ./AllNotes.enex --format csv --out tasks.csv
```

---

## Checks Reference

| Code | Severity | Scope | What It Detects |
| :--- | :--- | :--- | :--- |
| `MISSING_MEDIA` | Error | Integrity | `<en-media>` hash missing its corresponding Base64 `<resource>` |
| `INVALID_XML` | Error | Integrity | Truncated/malformed `.enex` XML or corrupted Base64 payload |
| `EMPTY_NOTE` | Info | Integrity | Blank note with no text, attachments, or encrypted blocks |
| `UPNOTE_FILE_20MB` | Error | UpNote | Attachment larger than 20 MB |
| `UPNOTE_LONG_NOTE` | Error | UpNote | Note body larger than 300,000 characters |
| `UPNOTE_BATCH_10K` | Warning | UpNote | Batch larger than 10,000 notes |
| `OBSIDIAN_UNSAFE_TAGS` | Warning | Obsidian | Tags with spaces, punctuation, or digits-only names |
| `OBSIDIAN_DUPLICATE_TITLE` | Warning | Obsidian | Duplicate titles inside the same notebook/file |
| `OBSIDIAN_HTML_TABLE` | Info | Obsidian | HTML tables that may flatten during Markdown conversion |
| `APPLE_LARGE_ENEX` | Warning | Apple Notes | Single `.enex` file larger than 100 MB |
| `APPLE_RISKY_ATTACHMENTS` | Warning | Apple Notes | Non-standard MIME attachments to spot-check after import |
| `APPLE_TASKS_METADATA` | Info | Apple Notes | Evernote v10 `<task>` items whose due dates will not migrate |
| `INTERNAL_EVERNOTE_LINKS` | Warning | Cross-app | `evernote:///` or `evernote.com/shard/` deep links |
| `ENCRYPTED_BLOCK` | Warning | Cross-app | `<en-crypt>` blocks that require decryption inside Evernote first |

---

## Prefer a Visual Browser Tool or Need to Export from Evernote First?

`enex-audit` works on `.enex` files you already have. Depending on your workflow, two companion resources may save you time:

1. **Free 100% Local Browser ENEX Toolkit (No Install, Zero Uploads):**  
   Run the same checks visually in your browser—plus sanitize Obsidian tags, inspect attachments, diff two backups, or convert `.enex` to Markdown/HTML—at [evernote-backup.aluo.app/tools/](https://evernote-backup.aluo.app/tools/).
2. **Backing up directly from Evernote or Yinxiang (印象笔记)?**  
   - **Terminal & ENEX-only (Open Source):** Use the MIT-licensed CLI [`vzhd1701/evernote-backup`](https://github.com/vzhd1701/evernote-backup) to sync to SQLite and export `.enex`, then audit the output with `enex-audit`.  
   - **Mac & Windows Desktop App (GUI):** If you want a visual desktop app that runs full local sync + verification reports and exports **ENEX, searchable offline HTML, and Obsidian-ready Markdown** together (including scheduled sync and Yinxiang support), see [Evernote Backup Tool](https://evernote-backup.aluo.app/) ([official releases & SHA-256 checksums](https://github.com/aluoapp/evernote-backup-tool)).

---

## Contributing

Bug reports, sanitized edge-case `.enex` fixtures, and PRs for additional target apps (Joplin, Notion, Logseq) are very welcome! See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

[MIT](LICENSE) © aluo.app
