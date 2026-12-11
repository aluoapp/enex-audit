# enex-audit（日本語ドキュメント）

> [English](README.md) · [简体中文](README.zh-CN.md) · [インストール不要のブラウザ版ツール](https://evernote-backup.aluo.app/enex-migration-checker/)

`enex-audit` は、Evernote の `.enex` エクスポートファイルを**ローカルで高速・省メモリ検証**する、依存関係ゼロ（Python 標準ライブラリのみ）の MIT オープンソース CLI ツールです。

### 主な機能

- **アーカイブ整合性チェック**：`<en-media>` 参照と `<resource>` 添付ファイル（PDF・画像）の MD5 照合により、欠損添付ファイルや破損 XML を検出。
- **移行先アプリ別の事前診断**：
  - **Apple メモ**：100 MB 超の単一 `.enex`、非標準 MIME 添付、移行されない Evernote v10 タスクを検出。
  - **Obsidian**：スペース・記号・数字のみの不正タグ、同一ノートブック内の同名ノート衝突、HTML テーブルを検出。
  - **UpNote**：20 MB 超の添付ファイル、30 万文字超のノート、1 万件超のバッチを検出。
- **無劣化ファイル分割**：ノート数（`--max-notes`）または容量（`--max-mb`）で大容量 `.enex` を分割。
- **タスク＆チェックリスト抽出**：Evernote v10 タスクとチェックボックスを Markdown / CSV に抽出。

### インストール＆実行

```bash
pipx install git+https://github.com/aluoapp/enex-audit.git

enex-audit check ./exports/ --target apple-notes
enex-audit split ./AllNotes.enex --max-mb 100 --out ./split_enex/
enex-audit extract-tasks ./AllNotes.enex --format markdown --out tasks.md
```

### 関連リソース

- **無料ブラウザ版ツール（完全ローカル処理・アップロードなし）**：[evernote-backup.aluo.app/tools/](https://evernote-backup.aluo.app/tools/)
- **Evernote 解約前バックアップガイド＆デスクトップアプリ**：[Evernote 解約方法とバックアップガイド](https://evernote-backup.aluo.app/ja/how-to-cancel-evernote-subscription/) · [Evernote Backup Tool（macOS / Windows）](https://evernote-backup.aluo.app/ja/download/)
