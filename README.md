<p align="center">
  <a href="#简体中文">简体中文</a> &nbsp;|&nbsp;
  <a href="#繁體中文">繁體中文</a> &nbsp;|&nbsp;
  <a href="#english">English</a> &nbsp;|&nbsp;
  <a href="#日本語">日本語</a>
</p>

---

<h1 id="简体中文" align="center">简体中文</h1>

<p align="center">
  <strong>FilePulse</strong> — 轻量级本地文件智能变更检测与自动同步引擎
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8+-blue.svg" alt="Python 3.8+" />
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License" />
  <img src="https://img.shields.io/badge/Dependencies-0-orange.svg" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/Version-v1.0.0-brightgreen.svg" alt="v1.0.0" />
</p>

<p align="center">
  <a href="https://github.com/gitstq/filepulse">GitHub</a>
</p>

---

## 🎉 项目介绍

FilePulse 是一款专为本地环境打造的轻量级文件变更检测与同步工具。它摒弃了传统方案中简单的时间戳比对机制，转而采用 **SHA256 内容哈希** 进行精准的文件指纹识别，确保每一次变更检测都建立在文件真实内容之上，而非依赖容易被篡改的元数据。

无论你是需要在项目目录与备份目录之间保持双向同步，还是只想在开发过程中实时监控文件变动，FilePulse 都能以极低的资源开销提供可靠的解决方案。整个项目 **零外部依赖**，仅使用 Python 标准库，开箱即用。

---

## ✨ 核心特性

- **SHA256 内容哈希检测** — 基于文件真实内容生成指纹，彻底告别时间戳误判
- **双向 / 单向同步** — 灵活选择同步方向，适配备份、镜像、协作等多种场景
- **6 种冲突解决策略** — `newer_wins`、`source_wins`、`target_wins`、`ask`、`skip`、`rename`，覆盖所有常见冲突场景
- **增量同步** — 仅传输发生实际变更的文件，大幅节省 I/O 与时间开销
- **同步后内容校验** — 每次同步完成后自动进行 SHA256 校验，确保数据完整性
- **Glob / 正则表达式规则引擎** — 精细控制需要包含或排除的文件，支持复杂匹配模式
- **纯终端 TUI 仪表盘** — 彩色输出、实时进度条、键盘快捷键，终端中的可视化体验
- **Dry-run 预览模式** — 执行前即可预览所有待操作文件，做到心中有数再动手
- **同步历史记录** — 完整记录每次同步的详细信息，方便审计与回溯
- **JSON 配置文件管理** — 将常用同步任务保存为配置文件，一键复用

---

## 🚀 快速开始

### 环境要求

- Python 3.8 或更高版本
- 无需安装任何第三方依赖

### 安装

```bash
# 从源码安装
git clone https://github.com/gitstq/filepulse.git
cd filepulse
pip install .
```

### 基本使用

```bash
# 监控目录变更
filepulse watch ./src

# 将源目录同步到目标目录
filepulse sync ./src ./backup

# 预览同步操作（不实际执行）
filepulse sync ./src ./backup --dry-run

# 查看目录状态
filepulse status ./src

# 生成默认配置文件
filepulse config generate

# 查看同步历史
filepulse history
```

---

## 📖 详细使用指南

### 进阶同步选项

```bash
# 指定冲突解决策略
filepulse sync ./src ./backup --conflict newer_wins

# 使用配置文件执行同步
filepulse sync --config myconfig.json

# 启用详细日志输出
filepulse sync ./src ./backup --verbose
```

### 配置文件说明

通过 `filepulse config generate` 生成默认配置文件后，可根据实际需求进行定制：

```json
{
  "source": "./src",
  "target": "./backup",
  "mode": "bidirectional",
  "conflict_strategy": "newer_wins",
  "rules": {
    "include": ["**/*.py", "**/*.md"],
    "exclude": ["**/__pycache__/**", "**/.git/**"]
  },
  "hash_algorithm": "sha256",
  "dry_run": false,
  "verbose": true
}
```

### 典型场景示例

**场景一：项目备份**

```bash
# 单向同步项目目录到备份目录，自动跳过冲突文件
filepulse sync ./myproject ./backup --mode oneway --conflict skip
```

**场景二：双向协作**

```bash
# 在两台机器的共享目录之间建立双向同步
filepulse sync ./workspace ./shared --mode bidirectional --conflict newer_wins
```

**场景三：选择性同步**

```bash
# 仅同步 Python 源码文件，排除测试和缓存
filepulse sync ./src ./dist --include "**/*.py" --exclude "**/test_*.py"
```

---

## 💡 设计思路与迭代规划

### 设计理念

FilePulse 的核心设计哲学是 **"内容即真相"** 。传统文件同步工具往往依赖文件修改时间（mtime）来判断变更，但 mtime 可以被 `touch` 命令、文件系统差异等因素轻易篡改。FilePulse 选择 SHA256 哈希作为文件指纹，从根本上消除了这类误判。

同时，我们坚持 **零外部依赖** 的原则。所有功能均基于 Python 标准库实现，这意味着你可以在任何安装了 Python 的环境中直接使用，无需担心依赖冲突或网络环境限制。

### 迭代规划

- **v1.1** — 支持文件系统事件驱动（inotify / FSEvents），降低轮询开销
- **v1.2** — 引入插件系统，支持自定义同步后钩子（如自动格式化、Lint 检查）
- **v2.0** — 提供网络同步能力，支持 SFTP / SMB 协议远程目录同步

---

## 🤝 贡献指南

我们欢迎任何形式的贡献！无论是提交 Bug 报告、提出功能建议，还是直接提交 Pull Request，都是对项目的宝贵支持。

1. Fork 本仓库
2. 创建特性分支：`git checkout -b feature/your-feature-name`
3. 提交变更：`git commit -m "feat: add your feature description"`
4. 推送分支：`git push origin feature/your-feature-name`
5. 发起 Pull Request

提交前请确保代码通过本地测试，并遵循项目现有的代码风格。

---

## 📄 开源协议

本项目基于 [MIT License](LICENSE) 开源，你可以自由使用、复制、修改、合并、发布、分发、再授权和/或销售本软件的副本。

---

<h1 id="繁體中文" align="center">繁體中文</h1>

<p align="center">
  <strong>FilePulse</strong> — 輕量級本地檔案智慧變更偵測與自動同步引擎
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8+-blue.svg" alt="Python 3.8+" />
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License" />
  <img src="https://img.shields.io/badge/Dependencies-0-orange.svg" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/Version-v1.0.0-brightgreen.svg" alt="v1.0.0" />
</p>

<p align="center">
  <a href="https://github.com/gitstq/filepulse">GitHub</a>
</p>

---

## 🎉 專案介紹

FilePulse 是一款專為本地環境打造的輕量級檔案變更偵測與同步工具。它摒棄了傳統方案中簡單的時間戳比對機制，轉而採用 **SHA256 內容雜湊** 進行精準的檔案指紋識別，確保每一次變更偵測都建立在檔案真實內容之上，而非依賴容易被竄改的中繼資料。

無論你是需要在專案目錄與備份目錄之間保持雙向同步，還是只想在開發過程中即時監控檔案變動，FilePulse 都能以極低的資源開銷提供可靠的解決方案。整個專案 **零外部依賴**，僅使用 Python 標準函式庫，開箱即用。

---

## ✨ 核心特性

- **SHA256 內容雜湊偵測** — 基於檔案真實內容產生指紋，徹底告別時間戳誤判
- **雙向 / 單向同步** — 彈性選擇同步方向，適配備份、鏡像、協作等多種場景
- **6 種衝突解決策略** — `newer_wins`、`source_wins`、`target_wins`、`ask`、`skip`、`rename`，涵蓋所有常見衝突場景
- **增量同步** — 僅傳輸發生實際變更的檔案，大幅節省 I/O 與時間開銷
- **同步後內容校驗** — 每次同步完成後自動進行 SHA256 校驗，確保資料完整性
- **Glob / 正規表示式規則引擎** — 精細控制需要包含或排除的檔案，支援複雜匹配模式
- **純終端 TUI 儀表板** — 彩色輸出、即時進度條、鍵盤快捷鍵，終端中的視覺化體驗
- **Dry-run 預覽模式** — 執行前即可預覽所有待操作檔案，做到心中有數再動手
- **同步歷史記錄** — 完整記錄每次同步的詳細資訊，方便稽核與回溯
- **JSON 設定檔管理** — 將常用同步任務儲存為設定檔，一鍵複用

---

## 🚀 快速開始

### 環境需求

- Python 3.8 或更高版本
- 無需安裝任何第三方依賴

### 安裝

```bash
# 從原始碼安裝
git clone https://github.com/gitstq/filepulse.git
cd filepulse
pip install .
```

### 基本使用

```bash
# 監控目錄變更
filepulse watch ./src

# 將來源目錄同步到目標目錄
filepulse sync ./src ./backup

# 預覽同步操作（不實際執行）
filepulse sync ./src ./backup --dry-run

# 查看目錄狀態
filepulse status ./src

# 產生預設設定檔
filepulse config generate

# 查看同步歷史
filepulse history
```

---

## 📖 詳細使用指南

### 進階同步選項

```bash
# 指定衝突解決策略
filepulse sync ./src ./backup --conflict newer_wins

# 使用設定檔執行同步
filepulse sync --config myconfig.json

# 啟用詳細日誌輸出
filepulse sync ./src ./backup --verbose
```

### 設定檔說明

透過 `filepulse config generate` 產生預設設定檔後，可根據實際需求進行定制：

```json
{
  "source": "./src",
  "target": "./backup",
  "mode": "bidirectional",
  "conflict_strategy": "newer_wins",
  "rules": {
    "include": ["**/*.py", "**/*.md"],
    "exclude": ["**/__pycache__/**", "**/.git/**"]
  },
  "hash_algorithm": "sha256",
  "dry_run": false,
  "verbose": true
}
```

### 典型場景示例

**場景一：專案備份**

```bash
# 單向同步專案目錄到備份目錄，自動跳過衝突檔案
filepulse sync ./myproject ./backup --mode oneway --conflict skip
```

**場景二：雙向協作**

```bash
# 在兩台機器的共享目錄之間建立雙向同步
filepulse sync ./workspace ./shared --mode bidirectional --conflict newer_wins
```

**場景三：選擇性同步**

```bash
# 僅同步 Python 原始碼檔案，排除測試和快取
filepulse sync ./src ./dist --include "**/*.py" --exclude "**/test_*.py"
```

---

## 💡 設計思路與迭代規劃

### 設計理念

FilePulse 的核心設計哲學是 **「內容即真相」** 。傳統檔案同步工具往往依賴檔案修改時間（mtime）來判斷變更，但 mtime 可以被 `touch` 指令、檔案系統差異等因素輕易竄改。FilePulse 選擇 SHA256 雜湊作為檔案指紋，從根本上消除了這類誤判。

同時，我們堅持 **零外部依賴** 的原則。所有功能均基於 Python 標準函式庫實現，這意味著你可以在任何安裝了 Python 的環境中直接使用，無需擔心依賴衝突或網路環境限制。

### 迭代規劃

- **v1.1** — 支援檔案系統事件驅動（inotify / FSEvents），降低輪詢開銷
- **v1.2** — 引入外掛系統，支援自訂同步後掛鉤（如自動格式化、Lint 檢查）
- **v2.0** — 提供網路同步能力，支援 SFTP / SMB 協定遠端目錄同步

---

## 🤝 貢獻指南

我們歡迎任何形式的貢獻！無論是提交 Bug 回報、提出功能建議，還是直接提交 Pull Request，都是對專案的寶貴支持。

1. Fork 本儲存庫
2. 建立特性分支：`git checkout -b feature/your-feature-name`
3. 提交變更：`git commit -m "feat: add your feature description"`
4. 推送分支：`git push origin feature/your-feature-name`
5. 發起 Pull Request

提交前請確保程式碼通過本地測試，並遵循專案現有的程式碼風格。

---

## 📄 開源協議

本專案基於 [MIT License](LICENSE) 開源，你可以自由使用、複製、修改、合併、發布、分發、再授權和/或銷售本軟體的副本。

---

<h1 id="english" align="center">English</h1>

<p align="center">
  <strong>FilePulse</strong> — Lightweight Local File Intelligent Change Detection & Auto Sync Engine
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8+-blue.svg" alt="Python 3.8+" />
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License" />
  <img src="https://img.shields.io/badge/Dependencies-0-orange.svg" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/Version-v1.0.0-brightgreen.svg" alt="v1.0.0" />
</p>

<p align="center">
  <a href="https://github.com/gitstq/filepulse">GitHub</a>
</p>

---

## 🎉 About

FilePulse is a lightweight file change detection and synchronization tool built for local environments. Rather than relying on simple timestamp comparisons found in traditional solutions, it uses **SHA256 content hashing** for precise file fingerprinting. Every change detection is grounded in the actual file content, not in metadata that can be easily manipulated.

Whether you need to keep a project directory and a backup directory in bidirectional sync, or simply want to monitor file changes in real time during development, FilePulse delivers a reliable solution with minimal resource overhead. The entire project has **zero external dependencies** and runs entirely on the Python standard library — ready to use out of the box.

---

## ✨ Core Features

- **SHA256 Content Hash Detection** — Generates fingerprints from actual file content, eliminating false positives caused by timestamp quirks
- **Bidirectional / Unidirectional Sync** — Flexible sync direction to suit backup, mirroring, and collaboration workflows
- **6 Conflict Resolution Strategies** — `newer_wins`, `source_wins`, `target_wins`, `ask`, `skip`, and `rename` cover every common conflict scenario
- **Incremental Sync** — Only transfers files that have actually changed, significantly reducing I/O and time costs
- **Post-sync Content Verification** — Automatically performs SHA256 verification after each sync to guarantee data integrity
- **Glob / Regex Rule Engine** — Fine-grained control over which files to include or exclude, with support for complex matching patterns
- **Pure Terminal TUI Dashboard** — Colorized output, real-time progress bars, and keyboard shortcuts for a visual experience right in your terminal
- **Dry-run Preview Mode** — Preview all pending operations before execution so you know exactly what will happen
- **Sync History** — Complete logs of every sync operation for auditing and traceability
- **JSON Configuration Management** — Save frequently used sync tasks as config files for one-command reuse

---

## 🚀 Quick Start

### Prerequisites

- Python 3.8 or later
- No third-party dependencies required

### Installation

```bash
# Install from source
git clone https://github.com/gitstq/filepulse.git
cd filepulse
pip install .
```

### Basic Usage

```bash
# Watch a directory for changes
filepulse watch ./src

# Sync a source directory to a target directory
filepulse sync ./src ./backup

# Preview sync operations without executing them
filepulse sync ./src ./backup --dry-run

# Show directory status
filepulse status ./src

# Generate a default configuration file
filepulse config generate

# View sync history
filepulse history
```

---

## 📖 Detailed Guide

### Advanced Sync Options

```bash
# Specify a conflict resolution strategy
filepulse sync ./src ./backup --conflict newer_wins

# Run sync using a configuration file
filepulse sync --config myconfig.json

# Enable verbose logging
filepulse sync ./src ./backup --verbose
```

### Configuration File

After generating a default config with `filepulse config generate`, customize it to fit your needs:

```json
{
  "source": "./src",
  "target": "./backup",
  "mode": "bidirectional",
  "conflict_strategy": "newer_wins",
  "rules": {
    "include": ["**/*.py", "**/*.md"],
    "exclude": ["**/__pycache__/**", "**/.git/**"]
  },
  "hash_algorithm": "sha256",
  "dry_run": false,
  "verbose": true
}
```

### Common Scenarios

**Scenario 1: Project Backup**

```bash
# One-way sync with automatic conflict skipping
filepulse sync ./myproject ./backup --mode oneway --conflict skip
```

**Scenario 2: Bidirectional Collaboration**

```bash
# Set up bidirectional sync between shared directories
filepulse sync ./workspace ./shared --mode bidirectional --conflict newer_wins
```

**Scenario 3: Selective Sync**

```bash
# Sync only Python source files, excluding tests and caches
filepulse sync ./src ./dist --include "**/*.py" --exclude "**/test_*.py"
```

---

## 💡 Design Philosophy & Roadmap

### Design Philosophy

FilePulse is built on the principle that **"content is truth."** Conventional file sync tools typically rely on modification time (mtime) to detect changes, but mtime can be trivially altered by commands like `touch` or by filesystem differences. FilePulse uses SHA256 hashing as the file fingerprint, eliminating these false positives at their root.

We also adhere strictly to a **zero external dependency** policy. Every feature is implemented using only the Python standard library, meaning you can use FilePulse in any environment with Python installed — no need to worry about dependency conflicts or network restrictions.

### Roadmap

- **v1.1** — Event-driven file system monitoring (inotify / FSEvents) to reduce polling overhead
- **v1.2** — Plugin system with custom post-sync hooks (e.g., auto-formatting, linting)
- **v2.0** — Network sync capabilities via SFTP / SMB protocols for remote directory synchronization

---

## 🤝 Contributing

Contributions of all kinds are welcome! Whether it's filing a bug report, suggesting a feature, or submitting a Pull Request, every contribution is valuable.

1. Fork this repository
2. Create a feature branch: `git checkout -b feature/your-feature-name`
3. Commit your changes: `git commit -m "feat: add your feature description"`
4. Push the branch: `git push origin feature/your-feature-name`
5. Open a Pull Request

Please ensure your code passes local tests and follows the project's existing code style before submitting.

---

## 📄 License

This project is licensed under the [MIT License](LICENSE). You are free to use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of the software.

---

<h1 id="日本語" align="center">日本語</h1>

<p align="center">
  <strong>FilePulse</strong> — 軽量級ローカルファイルインテリジェント変更検出＆自動同期エンジン
</p>

<p align="center">
  <img src="https://img.shields.io/badge/Python-3.8+-blue.svg" alt="Python 3.8+" />
  <img src="https://img.shields.io/badge/License-MIT-green.svg" alt="MIT License" />
  <img src="https://img.shields.io/badge/Dependencies-0-orange.svg" alt="Zero Dependencies" />
  <img src="https://img.shields.io/badge/Version-v1.0.0-brightgreen.svg" alt="v1.0.0" />
</p>

<p align="center">
  <a href="https://github.com/gitstq/filepulse">GitHub</a>
</p>

---

## 🎉 プロジェクトについて

FilePulse は、ローカル環境向けに開発された軽量ファイル変更検出・同期ツールです。従来のタイムスタンプ比較というシンプルなアプローチではなく、**SHA256 コンテンツハッシュ** による高精度なファイルフィンガープリント識別を採用しています。すべての変更検出はファイルの実際のコンテンツに基づいて行われ、簡単に改ざん可能なメタデータには依存しません。

プロジェクトディレクトリとバックアップディレクトリの双方向同期を維持したい場合でも、開発中のファイル変更をリアルタイムで監視したい場合でも、FilePulse は最小限のリソース消費で信頼性の高いソリューションを提供します。プロジェクト全体が **外部依存ゼロ** で、Python 標準ライブラリのみで動作するため、インストール直後からすぐに使い始められます。

---

## ✨ 主な機能

- **SHA256 コンテンツハッシュ検出** — ファイルの実際の内容からフィンガープリントを生成し、タイムスタンプによる誤検出を完全に排除
- **双方向 / 一方向同期** — バックアップ、ミラーリング、コラボレーションなど、さまざまなユースケースに対応
- **6種の競合解決戦略** — `newer_wins`、`source_wins`、`target_wins`、`ask`、`skip`、`rename` の6つで一般的な競合シナリオを網羅
- **増分同期** — 実際に変更されたファイルのみを転送し、I/O と所要時間を大幅に削減
- **同期後コンテンツ検証** — 同期完了後に自動で SHA256 検証を実行し、データ整合性を保証
- **Glob / 正規表現ルールエンジン** — 複雑なマッチングパターンをサポートし、包含・除外ファイルをきめ細かく制御
- **Pure TUI ダッシュボード** — カラー出力、リアルタイムプログレスバー、キーボードショートカットでターミナル上にビジュアルな体験を提供
- **Dry-run プレビューモード** — 実行前にすべての保留中操作をプレビューし、何が起こるかを事前に把握
- **同期履歴** — すべての同期操作の詳細なログを記録し、監査とトレーサビリティに対応
- **JSON 設定ファイル管理** — よく使う同期タスクを設定ファイルとして保存し、ワンコマンドで再利用可能

---

## 🚀 クイックスタート

### 動作環境

- Python 3.8 以降
- サードパーティ依存なし

### インストール

```bash
# ソースコードからインストール
git clone https://github.com/gitstq/filepulse.git
cd filepulse
pip install .
```

### 基本的な使い方

```bash
# ディレクトリの変更を監視
filepulse watch ./src

# ソースディレクトリをターゲットディレクトリに同期
filepulse sync ./src ./backup

# 同期操作をプレビュー（実際には実行しない）
filepulse sync ./src ./backup --dry-run

# ディレクトリのステータスを表示
filepulse status ./src

# デフォルト設定ファイルを生成
filepulse config generate

# 同期履歴を表示
filepulse history
```

---

## 📖 詳細ガイド

### 高度な同期オプション

```bash
# 競合解決戦略を指定
filepulse sync ./src ./backup --conflict newer_wins

# 設定ファイルを使用して同期を実行
filepulse sync --config myconfig.json

# 詳細ログ出力を有効化
filepulse sync ./src ./backup --verbose
```

### 設定ファイルについて

`filepulse config generate` でデフォルト設定ファイルを生成した後、用途に合わせてカスタマイズできます：

```json
{
  "source": "./src",
  "target": "./backup",
  "mode": "bidirectional",
  "conflict_strategy": "newer_wins",
  "rules": {
    "include": ["**/*.py", "**/*.md"],
    "exclude": ["**/__pycache__/**", "**/.git/**"]
  },
  "hash_algorithm": "sha256",
  "dry_run": false,
  "verbose": true
}
```

### 典型的なユースケース

**ケース1：プロジェクトのバックアップ**

```bash
# 一方向同期で競合ファイルを自動スキップ
filepulse sync ./myproject ./backup --mode oneway --conflict skip
```

**ケース2：双方向コラボレーション**

```bash
# 共有ディレクトリ間で双方向同期を設定
filepulse sync ./workspace ./shared --mode bidirectional --conflict newer_wins
```

**ケース3：選択的同期**

```bash
# Python ソースファイルのみを同期し、テストとキャッシュを除外
filepulse sync ./src ./dist --include "**/*.py" --exclude "**/test_*.py"
```

---

## 💡 設計思想とロードマップ

### 設計思想

FilePulse の中核にある設計哲学は **「コンテンツこそが真実」** です。従来のファイル同期ツールは多くの場合、変更検出にファイルの更新日時（mtime）に依存していますが、mtime は `touch` コマンドやファイルシステムの差異によって簡単に改変されます。FilePulse は SHA256 ハッシュをファイルフィンガープリントとして採用し、こうした誤検出を根本から排除しています。

また、**外部依存ゼロ** の方針を厳格に守っています。すべての機能は Python 標準ライブラリのみで実装されているため、Python がインストールされた任意の環境でそのまま使用でき、依存関係の競合やネットワーク制限を気にする必要はありません。

### ロードマップ

- **v1.1** — イベント駆動型ファイルシステム監視（inotify / FSEvents）によるポーリングオーバーヘッドの削減
- **v1.2** — プラグインシステムとカスタム同期後フックの導入（自動フォーマット、Lint チェックなど）
- **v2.0** — SFTP / SMB プロトコルを介したネットワーク同期機能によるリモートディレクトリ同期

---

## 🤝 コントリビューション

あらゆる形式のコントリビューションを歓迎します！バグ報告、機能提案、Pull Request のいずれもプロジェクトにとって貴重な貢献です。

1. このリポジトリを Fork する
2. フィーチャーブランチを作成：`git checkout -b feature/your-feature-name`
3. 変更をコミット：`git commit -m "feat: add your feature description"`
4. ブランチをプッシュ：`git push origin feature/your-feature-name`
5. Pull Request を作成する

提出前に、コードがローカルテストを通過し、プロジェクトのコーディングスタイルに準拠していることを確認してください。

---

## 📄 ライセンス

本プロジェクトは [MIT License](LICENSE) の下で公開されています。ソフトウェアのコピーの使用、複製、修改、結合、公開、配布、サブライセンス、および/または販売を自由に行うことができます。
