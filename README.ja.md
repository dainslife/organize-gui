# organize-gui

[한국어](./README.md) | [English (by Gemini Neon)](./README.en.md) | [日本語 (by Gemini Neon)](./README.ja.md)

🌐 公式サイト：**https://dainslife.github.io/organize-gui/**

オープンソースのファイル整理自動化 CLI ツール [**tfeldmann/organize**](https://github.com/tfeldmann/organize)（`organize-tool` v3）と連携して動作する、**軽量な macOS ネイティブ GUI / TUI コンパニオンアプリ**です。

> **AI による開発の明記**: 本プロジェクトのソースコード、ドキュメント、パッケージングスクリプト、アイコン生成コードはすべて **純粋に AI（Gemini および OpenCode エージェント）によって作成**されました。  
> **翻訳に関する明記**: 本日本語 README（`README.ja.md`）、英語 README（`README.en.md`）、およびアプリ内の英語・日本語 UI は **Gemini Neon** を通じて作成されました。

## 連携元プロジェクトについて

`organize-gui` は独立したファイル整理エンジンではなく、[**tfeldmann/organize**](https://github.com/tfeldmann/organize)（`organize-tool` v3）の `config.yaml` を視覚的に編集・検証・実行し、macOS の `launchd` スケジュールを管理するための**連携用フロントエンドツール**です。

- 本プロジェクトは `tfeldmann/organize` の公式ツールではなく、原作者（Thomas Feldmann 氏）との提携・推奨関係はありません。
- 実際のファイル移動・リネーム・ゴミ箱移動・削除・PDF テキスト抽出などは、ローカルにインストールされた `organize` CLI が実行します。

## 主な機能

- **軽量な macOS ネイティブ `.app`（`Organize GUI.app`）**: Electron などの重いランタイムを使わず、Python 標準ライブラリ（`tkinter`/`ttk`, `curses`, `plistlib`, `urllib`）と `PyYAML` のみで動作します。`/Applications` や Dock に配置して通常の Mac アプリのように起動でき、ウィンドウタイトルと **設定 / 情報** から現在のバージョンを確認できます。
- **視覚的ルールエディタ & YAML 全体編集**: ルールの `ON/OFF` 切替、並び替え、複製・削除、macOS フォルダ選択ダイアログ、主要フィルター・アクションのワンクリック挿入、`config.yaml` 原文の直接編集に対応しています。
- **自然言語によるルール生成（ローカル解析 + LLM 構文ハーネス）**:
  - **ローカル解析（オフライン・無料・即時）**: API キー不要で自然言語から `organize` v3 ルールを即座に生成します。
  - **LLM 生成（任意機能）**: Google Gemini、OpenAI、Anthropic Claude、OpenRouter、OpenCode Go、ローカル Ollama、および OpenAI 互換カスタムエンドポイントに対応。生成された YAML は `organize` v3 構文ハーネス（`organize_gui/harness.py`）が自動検証・補正します。
- **macOS ネイティブ自動実行スケジューラ（`launchd`）**: `~/Library/LaunchAgents/dev.organizegui.organize.plist` を自動管理し、定期実行（`StartInterval`）、毎日・毎週指定時刻（`StartCalendarInterval`）、フォルダ変更監視（`WatchPaths`）を**アプリ終了中でも待機メモリ 0MB** で実行できます。
- **アプリ内多言語対応（韓国語・英語・日本語）と内蔵マニュアル**: **設定 / 情報** から表示言語とマニュアルを即時に切り替えられ、GitHub リポジトリ（`https://github.com/dainslife/organize-gui`）へのリンクも備えています。
- **安全設計**: 保存（`⌘S`）時のアトミック書き込み（`os.replace`）と `config.yaml.bak` 自動バックアップ、`構文チェック` → `シミュレーション` → `実行` の安全なワークフローを提供します。

## オフライン動作とプライバシーについて

- **基本機能は 100% オフライン / 個人情報収集なし**: ルール編集、ローカル自然言語解析、`organize` 実行、`launchd` スケジューリング、多言語 UI、設定保存などの基本機能はすべて**完全にオフラインのローカル環境**で動作します。本アプリにはテレメトリや解析機能、外部送信コードは一切含まれておらず、個人情報やファイル一覧を収集・送信することはありません。
- **LLM 機能利用時のプライバシーと責任範囲**: 利用者が任意で API キーやエンドポイントを設定して LLM 機能を使用する場合、入力したプロンプトは利用者の端末から利用者が選択した LLM サーバー提供者へ直接送信されます。LLM 利用に伴うプライバシー・データ保管・学習利用・セキュリティ・課金に関する問題は**すべて利用者と選択した LLM 提供者との間の問題**であり、本アプリおよび本リポジトリは一切関与せず責任を負いません。
- **ローカル設定ファイル**: API キーは `~/.config/organize-gui/settings.json`（パーミッション `0600`）、UI 言語設定は `~/.config/organize-gui/ui.json` にローカル保存されます。

## はじめ方

### 1. 本体の `organize-tool` をインストール
```bash
uv tool install organize-tool
# または
pip install organize-tool
```

### 2. `organize-gui` のインストール
```bash
# Homebrew（個人タップ）
brew install dainslife/tap/organize-gui

# または pip / uv
pip install organize-gui        # または: uv tool install organize-gui
```
ターミナルで `organize-gui` を実行すると GUI が起動します。

### 3. ソースからのビルドと起動
```bash
# macOS .app バンドルをビルドして起動
python3 scripts/build_app.py
open "Organize GUI.app"

# ターミナルから直接起動
python3 -m organize_gui          # GUI 起動（デフォルト）
python3 -m organize_gui --tui    # ターミナル TUI（任意）
```

> **macOS Gatekeeper について**: 他の Mac からダウンロードした未署名の `Organize GUI.app` を開く際に *「開発元が未確認」* の警告が出た場合は、Finder で `Organize GUI.app` を **右クリック → 開く** か、ターミナルで `xattr -cr "Organize GUI.app"` を実行してから起動してください。

## オープンソースおよびサードパーティ表記

本プロジェクトは以下のオープンソースソフトウェアと連携・依存しています。
- [**tfeldmann/organize**](https://github.com/tfeldmann/organize)（`organize-tool`）— MIT License
- [**PyYAML**](https://github.com/yaml/pyyaml) — MIT License
- **Python Standard Library** — Python Software Foundation License

- **本プロジェクトのライセンス**: `organize-gui` は [MIT License](./LICENSE) で提供されます。利用・改変・再配布は自由で、全文は [`LICENSE`](./LICENSE) をご覧ください。
- **コントリビューション**: バグ報告と Pull Request を歓迎します。PR の前に `python3 -m unittest discover -s tests` の通過を確認してください。AI エージェント（Copilot・Claude・Gemini 等）を活用した貢献も歓迎します。レビューは人間が行います。
- **セキュリティ報告**: 脆弱性は公開イシューではなく、[`SECURITY.md`](./SECURITY.md) の手順に従って非公開で報告してください。

バージョンごとの更新履歴およびエージェント向け保守ガイドは [`CHANGELOG.md`](./CHANGELOG.md) をご覧ください。

## 支援 (Donate)

organize-gui が役に立った場合は、[GitHub Sponsors](https://github.com/sponsors/dainslife) で作者を支援できます。

- 支援金は **organize-gui の作者（個人）** に帰属し、本体プロジェクト [tfeldmann/organize](https://github.com/tfeldmann/organize) とは無関係です。

## 免責事項 (Disclaimer)

本ソフトウェアは明示・黙示を問わず一切の保証なく **「現状のまま (AS IS)」** 提供されます。ファイル自動化ルール（`move`, `rename`, `trash`, `delete`, `shell`, `python` 等）はローカルファイルを恒久的に変更または削除する可能性があります。

- ルールを実行する前、または `launchd` 自動実行に登録する前に、必ず **シミュレーション（`organize sim`）** で対象を確認し、重要なデータのバックアップを取得してください。
- 本ソフトウェア（および AI が生成したコード・ルール）の利用により生じたデータ損失、ファイル破損、API 利用料金、その他一切の直接的・間接的損害について、作成者およびコントリビューターは法的責任を負いません。
