# Contributing to `enex-audit`

Thank you for helping improve `enex-audit`!

## Guidelines

1. **Zero external runtime dependencies**: Keep `enex_audit/` strictly Python 3.9+ standard library so users can run or install it anywhere without dependency conflicts.
2. **Privacy-safe fixtures**: If you submit an `.enex` sample to reproduce an edge case, scrub all personal titles, text, attachments, and account identifiers first.
3. **Tests required**: Run `python -m unittest discover -s tests -v` before opening a pull request.

## Ideas for Contributions

- Additional migration target rules (e.g., Joplin, Notion, Logseq, Bear)
- Edge-case ENML parsing tests (legacy Evernote v6 / Yinxiang `.enex` quirks)
- Additional output formats (Markdown summary tables, SARIF)
