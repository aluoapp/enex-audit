# enex-audit（简体中文说明）

> [English](README.md) · [日本語](README.ja.md) · [免费浏览器在线版（免安装、纯本地处理）](https://evernote-backup.aluo.app/enex-migration-checker/)

`enex-audit` 是一款**零外部依赖、MIT 开源的 Python 命令行工具**，采用流式解析处理数 GB 的 Evernote / 印象笔记（Yinxiang）`.enex` 导出文件，帮助你：

- **完整性校验**：核对正文 `<en-media>` 哈希与 Base64 `<resource>` 附件数据，找出静默缺失的图片/PDF 附件或截断损坏的 XML。
- **迁移前兼容性预检**：
  - **Obsidian**：定位含空格/特殊符号或纯数字的异常标签、同笔记本重名标题冲突、复杂 HTML 表格。
  - **UpNote**：自动标出超过 20 MB 的单附件、超过 30 万字符的超长笔记及超过 1 万条的导入批次。
  - **Apple 备忘录**：检测超过 100 MB 的单 `.enex` 文件、非常规附件 MIME 类型及 Evernote v10 `<task>` 待办丢失风险。
  - **跨软件通用风险**：定位 `<en-crypt>` 加密文本块与 `evernote:///` 内部笔记链接。
- **无损拆分大文件**：按笔记条数（`--max-notes`）或文件体积上限（`--max-mb`）无损切分 `.enex`。
- **提取待办与复选框**：将 Evernote v10 任务与内联复选框导出为 CSV 或 Markdown 清单。

## 安装与使用

需要 Python 3.9+（纯标准库，无需安装任何第三方包）：

```bash
pipx install git+https://github.com/aluoapp/enex-audit.git

# 检查整个导出目录
enex-audit check ./exports/

# 按目标软件专项预检
enex-audit check ./Work.enex --target obsidian
enex-audit check ./Work.enex --target upnote

# 无损按 100 MB 拆分大文件
enex-audit split ./AllNotes.enex --max-mb 100 --out ./split_enex/

# 导出待办事项
enex-audit extract-tasks ./AllNotes.enex --format markdown --out tasks.md
```

## 相关配套资源

- **不想装 Python？** 直接使用纯浏览器本地运行的 [8 款免费 ENEX 工具箱](https://evernote-backup.aluo.app/tools/)（含 ENEX 查看器、标签批量清洗、备份差异对比与 Markdown 转换，零文件上传）。
- **还没从印象笔记 / Evernote 导出？**
  - 命令行开源方案：[`vzhd1701/evernote-backup`](https://github.com/vzhd1701/evernote-backup)（印象笔记使用 `--backend china`）。
  - 图形化桌面端方案：[Evernote Backup Tool](https://evernote-backup.aluo.app/zh-cn/yinxiang-backup/)（支持 macOS / Windows，本地全量同步与校验报告，同时导出 ENEX、可搜索离线 HTML 与 Obsidian Markdown，免费试用可导出 50 条完整笔记）。
