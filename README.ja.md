# organize-gui

[한국어](./README.md) | [English (by Gemini Neon)](./README.en.md) | [日本語 (by Gemini Neon)](./README.ja.md)

🌐 公式サイト：**https://dainslife.github.io/organize-gui/**

オープンソースのファイル整理自動化 CLI ツール [**tfeldmann/organize**](https://github.com/tfeldmann/organize)（`organize-tool` v3）と連携して動作する、**軽量な macOS ネイティブ GUI コンパニオンアプリ**です。

> **オープンソース表記（Upstream Attribution）**
> `organize-gui` は [**tfeldmann/organize**](https://github.com/tfeldmann/organize) の公式プロジェクトではなく、**独立したコンパニオン GUI ラッパー**です。実際のファイル整理エンジンは MIT License で配布される `organize-tool` であり、本アプリはその `config.yaml` を編集・検証・実行・スケジュールするだけです。ライセンス全文と著作権表示は [`THIRD_PARTY_LICENSES`](./THIRD_PARTY_LICENSES) に収録されています。
> **ワンコマンド・ゼロ設定インストール:** `brew install dainslife/tap/organize-gui` — Homebrew が検証済みの `organize-tool` v3.x（現在 3.4.0 固定）エンジンをアプリ専用 venv に同梱するため、**別途 `pip`/`uv` でのエンジンインストールは不要です**。

> **AI による開発の明記**: 本プロジェクトのソースコード、ドキュメント、パッケージングスクリプト、アイコン生成コードはすべて **純粋に AI（Gemini および OpenCode エージェント）によって作成**されました。  
> **翻訳に関する明記**: 本日本語 README（`README.ja.md`）、英語 README（`README.en.md`）、およびアプリ内の英語・日本語 UI は **Gemini Neon** を通じて作成されました。

## 連携元プロジェクトについて

`organize-gui` は独立したファイル整理エンジンではなく、[**tfeldmann/organize**](https://github.com/tfeldmann/organize)（`organize-tool` v3）の `config.yaml` を視覚的に編集・検証・実行し、macOS の `launchd` スケジュールを管理するための**連携用フロントエンドツール**です。

- 本プロジェクトは `tfeldmann/organize` の公式ツールではなく、原作者（Thomas Feldmann 氏）との提携・推奨関係はありません。
- 実際のファイル移動・リネーム・ゴミ箱移動・削除・PDF テキスト抽出などは、ローカルにインストールされた `organize` CLI が実行します。

## 主な機能

- **軽量な macOS ネイティブ `.app`（`Organize GUI.app`）**: Electron などの重いランタイムを使わず、Python 標準ライブラリ（`tkinter`/`ttk`, `curses`, `plistlib`, `urllib`）と `PyYAML` のみで動作します。`/Applications` や Dock に配置して通常の Mac アプリのように起動でき、ウィンドウタイトルと **設定 / 情報** から現在のバージョンを確認できます。
- **同梱エンジンの自動解決と検証**: `organize` 実行ファイルを **ユーザー指定パス → Homebrew が `libexec` に同梱した venv → システム PATH** の順で解決します。起動時に `<binary> --version` で実行可否とバージョンを検証し、無効なパスは GUI ダイアログで案内して同梱エンジンへ自動フォールバックします。**設定 / 情報 → エンジン / 実行ファイルのパス** で現在のパス・バージョンを確認し、pipx/uv 管理のエンジンを指定したり、**同梱の既定値に戻す**こともできます。
- **ルール一覧の複数選択・右クリック・選択範囲の実行**: クリック・`⌘`/`Ctrl`+クリック・`Shift`+クリックで複数のルールを選択できます。選択があると上部の **[シミュレーション]/[実行]** ボタンが「選択したN件を…」に変わり、現在の編集内容を `--stdin` スナップショットとして渡して選択ルールのみを検査・シミュレーション・実行します（`config.yaml` は保存しません）。一覧の空き領域クリックまたは `Esc` で選択を解除すると「すべて…」となり全ルールが対象です。ルールを右クリックすると、このルールのみチェック/シミュレーション/実行、名前変更、複製、有効/無効、上下移動、削除ができます。
- **視覚的ルールエディタ & YAML 全体編集**: ルールの `ON/OFF` 切替、並び替え、複製・削除、macOS フォルダ選択ダイアログ、主要フィルター・アクションのワンクリック挿入、`config.yaml` 原文の直接編集に対応しています。
- **自然言語によるルール生成（ローカル解析 + LLM 構文ハーネス）**:
  - **ローカル解析（オフライン・無料・即時）**: API キー不要で自然言語から `organize` v3 ルールを即座に生成します。
  - **LLM 生成（任意機能）**: Google Gemini、OpenAI、Anthropic Claude、OpenRouter、OpenCode Go、ローカル Ollama、および OpenAI 互換カスタムエンドポイントに対応。生成された YAML は別依存パッケージ `organize-harness`（SHA-256 整合性ピン留め）が自動検証・補正します。
  - **ファイル種別分類ハーネス**: 「文書/スプレッドシート/プレゼン資料/画像/デザイン/3D/電子書籍/圧縮/データ/設定/コード」などを一貫した拡張子リストに変換できるよう、20 カテゴリ・約 490 拡張子の分類表をシステムプロンプトに内蔵。`extension` フィルタにカテゴリ語が来た場合は実際の拡張子リストへ自動展開・正規化します。韓国ハンコム(HWP/HWPX/HWT/HML/GUL・CELL・SHOW・ALZ/EGG)、日本 Ichitaro(JTD/JTT)、中国 WPS(WPS/WPT・ET/ETT・DPS/DPT)・OFD/CAJ/CEB、iWork(PAGES/NUMBERS/KEY)、OpenDocument(ODT/ODS/ODP)、WordPerfect/AbiWord/StarOffice、XPS、電子書籍(EPUB/MOBI/AZW3/FB2/DJVU/CBZ/CBR) など各国の非主流文書も含みます。
  - **自動生成セーフティポリシー（不正利用・サボタージュ対策）**: LLM・ローカル解析が生成したルールは、エディタに適用される前にハーネスが強制検査します。`shell`/`python`/`write`/`symlink`/`hardlink`/永久 `delete` アクションと `python` フィルタを禁止（削除は `trash` のみ）、システムフォルダ・ホーム全体・`~/Library`/`~/.ssh`/`~/.config` などの機密フォルダ・ボリュームルート・パストラバーサル・危険なプレースホルダーを拒否、`trash`/`rename` には実効的な絞り込みフィルタが必須（`filter_mode: any` では全フィルタ）、`{path.unlink()}` など許可リスト外のテンプレート呼び出しを禁止、応答 32KB・フィルタ 32・アクション 16・パス 16 の上限。違反時は LLM へエラーを返して 1 回自動修正し、なお違反なら拒否（`refusal:` 応答は即座に理由を表示）、ローカル解析も同ポリシーで遮断します。手動編集/YAML にはこの自動生成ポリシーを強制しませんが、別途 **誤操作ガード** が 3 回警告します。
  - **誤操作ガード — 恒久損失・破滅的結果に 3 回警告 & `[許可済み]`**: `delete`、`shell`/`python`（アクション・フィルタ）、`write`、`on_conflict: overwrite`、ファイル内容由来のプレースホルダー先、シミュレーション中でも実行されるテンプレートのメソッド呼び出し（`{path.unlink()}` など）など **元に戻せない損失** と、フィルタなし/全体一致での `trash`・`move`・`copy`・`rename`・リンク、ホーム全体・システム・機密フォルダ・ボリュームルート・パス逸脱という **破滅的結果** を検出します。危険ルールの **作成**（YAML 適用、プリセット・レシピ追加、複製、LLM・ローカル生成の適用、危険ルールの保存）は **毎回必ず 3 回** 既定値「いいえ」の確認を表示し、1 回でもキャンセルすると中止します。**実行**（全体/選択/右クリック）では 3 回確認後にそのルールへ **`[許可済み]` タグ** を付け、`~/.config/organize-gui/approved_rules.json` に内容ハッシュで保存します。**許可済みルール** は以後の作成・実行・ルーティン登録で 3 回警告を省略します（通常の実行確認は残る／内容を少しでも編集すると許可が解除され再び 3 回警告）。シミュレーションは `python` フィルタや `run_in_simulation` コードがある場合のみ、自動実行（ルーティン）登録は有効な危険ルールがあれば 3 回警告します（登録だけでは許可されません）。
  - **外部ハーネス依存とユーザー定義ハーネス**: ハーネスは **別の GitHub リポジトリ** [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness) の独立パッケージ（`v1.0.1` タグ固定）に完全分離され、アプリは固定 SHA-256 マニフェスト（`organize_gui/harness_manifest.json`）と一致する場合のみ制作者提供ハーネスを別途呼び出します。LLM 設定の **ルール生成ハーネス** には **制作者提供ハーネス** / **ユーザー定義ハーネス** のラジオボタンがあります。制作者提供ハーネスを選ぶと、ユーザー定義ハーネス領域（パス・検索・作成・案内）は **取り消し線 + グレー文字で無効化** されます。ユーザー定義ハーネスは **検索…**（Finder のファイル選択）または **作成**（OrGui 設定領域 `~/.config/organize-gui/harnesses/` にテンプレートを作成してパスを設定）で選び、信頼するローカル Python コードとして実行され、整合性検証の対象外です。ただし **保存するとき** と **それを使ってルールを生成するたび** に 3 回の誤操作警告の後にのみ実行されます。危険度評価と誤操作ガードは、どのハーネスを選んでも検証済みの制作者提供ハーネス基準で動作します。
- **macOS ネイティブ自動実行スケジューラ（`launchd`）**: `~/Library/LaunchAgents/dev.organizegui.organize.plist` を自動管理し、定期実行（`StartInterval`）、毎日・毎週指定時刻（`StartCalendarInterval`）、フォルダ変更監視（`WatchPaths`）を**アプリ終了中でも待機メモリ 0MB** で実行できます。
- **アプリ内多言語対応（韓国語・英語・日本語）と内蔵マニュアル**: **設定 / 情報** から表示言語とマニュアルを即時に切り替えられ、GitHub リポジトリ（`https://github.com/dainslife/organize-gui`）へのリンクも備えています。
- **安全設計**: 保存（`⌘S`）時のアトミック書き込み（`os.replace`）と `config.yaml.bak` 自動バックアップ、`構文チェック` → `シミュレーション` → `実行` の安全なワークフローを提供します。シミュレーション・実行に時間制限はなく、**[■ 停止]**（`⌘.`）でいつでも止められます（停止前の出力はコンソールに残ります）。3段階警告の対象となる未承認の危険なルールはルール一覧に `⚠` で表示されます。ショートカット: `⌘S` 保存、`⇧⌘S` 名前を付けて保存、`⌘O` 開く、`⌘N` 新規ルール、`⌘.` 停止。

## オフライン動作とプライバシーについて

- **基本機能は 100% オフライン / 個人情報収集なし**: ルール編集、ローカル自然言語解析、`organize` 実行、`launchd` スケジューリング、多言語 UI、設定保存などの基本機能はすべて**完全にオフラインのローカル環境**で動作します。本アプリにはテレメトリや解析機能、外部送信コードは一切含まれておらず、個人情報やファイル一覧を収集・送信することはありません。
- **LLM 機能利用時のプライバシーと責任範囲**: 利用者が任意で API キーやエンドポイントを設定して LLM 機能を使用する場合、入力したプロンプトは利用者の端末から利用者が選択した LLM サーバー提供者へ直接送信されます。LLM 利用に伴うプライバシー・データ保管・学習利用・セキュリティ・課金に関する問題は**すべて利用者と選択した LLM 提供者との間の問題**であり、本アプリおよび本リポジトリは一切関与せず責任を負いません。
- **ローカル設定ファイル**: API キーは `~/.config/organize-gui/settings.json`（パーミッション `0600`）、UI 言語設定は `~/.config/organize-gui/ui.json`、カスタムエンジンパスは `~/.config/organize-gui/engine.json` にローカル保存されます。organize の `config.yaml` はエディタで明示的に保存したときのみ変更されます。

## はじめ方

### DMG でインストール（Apple Silicon・依存関係をすべて同梱）
[Releases](https://github.com/dainslife/organize-gui/releases) から `organize-gui-<バージョン>-macos-arm64.dmg` をダウンロードして開き、`Organize GUI.app` を `Applications` にドラッグすればインストール完了です。アプリには **Python 3.12 + Tcl/Tk、PyYAML、`organize-tool` 3.4.0 エンジン、検証済みの `organize-harness`** がすべて含まれているため、Homebrew・pip・Python を別途インストールする必要はありません。設定 / 情報ではエンジンが `同梱` と表示され、自動実行 (launchd) もアプリ内のエンジンを使います。確認: `"/Applications/Organize GUI.app/Contents/MacOS/Organize GUI" --self-test`。アプリは公証されていないため、初回起動がブロックされた場合は **システム設定 → プライバシーとセキュリティ →「このまま開く」** を押すか、`xattr -cr "/Applications/Organize GUI.app"` を実行してください。（Intel Mac は下記の Homebrew または pip を使ってください。）

### 1. Homebrew ワンコマンドインストール（推奨）
```bash
brew install dainslife/tap/organize-gui
organize-gui
```
Homebrew formula が `organize-tool` v3.4.0（固定）と依存パッケージを **アプリ専用 venv**（`$(brew --prefix)/opt/organize-gui/libexec`）にインストールし、`bin/` には `organize-gui` ランチャーだけをリンクします。既存の `/opt/homebrew/bin/organize` CLI は上書きされません。

- 既存の `~/.config/organize/config.yaml`（または `~/Library/Application Support/organize/config.yaml`）は起動時に読み取るだけで、エディタで明示的に保存したときのみ更新されます。
- pipx/uv/システム Python 管理の `organize` がある場合は **設定 / 情報 → エンジン / 実行ファイルのパス** で指定できます。**同梱の既定値に戻す** でいつでも Homebrew 同梱エンジンに戻せます。
- `launchd` の自動実行は解決済みエンジンの **絶対パス** を plist に記録するため、アプリ終了後も同じエンジンで実行されます。

### 2. pip / uv でのインストール（エンジンは別選択）
```bash
# エンジンも同じ venv にインストール
pip install "organize-gui[engine]"

# または既存の organize-tool をそのまま利用
pip install organize-gui
```
> ハーネスは別リポジトリ [`dainslife/organize-harness`](https://github.com/dainslife/organize-harness) で開発・配布され、PyPI の `organize-harness==1.0.1` としてインストールされます（アプリはインストール済みコピーを SHA-256 マニフェストで追加検証）。ソースチェックアウトでテストを実行する前に `pip install organize-harness==1.0.1` を実行してください。`python3 scripts/build_app.py` はインストール済みの外部パッケージを `Organize GUI.app` に同梱します。このリポジトリ内にハーネスのソースはありません。
別途インストールしたエンジンは `sys.prefix/bin/organize`、次にシステム PATH の順で検出されます。

### 3. ソースからのビルドと起動
```bash
# macOS .app バンドルをビルドして起動（LICENSE/THIRD_PARTY_LICENSES も同梱）
python3 scripts/build_app.py
open "Organize GUI.app"

# ターミナルから直接起動
python3 -m organize_gui          # GUI 起動

# リリース用の自己完結 DMG をビルド（uv が必要、動作に必要なファイルのみ）
python3 scripts/build_release.py # -> dist/organize-gui-<version>-macos-<arch>.dmg
```

### 4. Homebrew formula をローカルソースでテスト
```bash
# リリースタグではなく現在の作業ツリーでビルド（開発者向け）
brew install --build-from-source --HEAD dainslife/tap/organize-gui
brew test dainslife/tap/organize-gui
```

> **macOS Gatekeeper について**: 他の Mac からダウンロードした未署名の `Organize GUI.app` を開く際に *「開発元が未確認」* の警告が出た場合は、Finder で `Organize GUI.app` を **右クリック → 開く** か、ターミナルで `xattr -cr "Organize GUI.app"` を実行してから起動してください。

## オープンソースおよびサードパーティ表記

本プロジェクトは以下のオープンソースソフトウェアと連携・依存しています。
- [**tfeldmann/organize**](https://github.com/tfeldmann/organize)（`organize-tool`）— MIT License, Copyright (c) Thomas Feldmann
- [**PyYAML**](https://github.com/yaml/pyyaml) — MIT License
- **Python Standard Library** — Python Software Foundation License

- **ライセンス全文**: upstream の MIT ライセンス全文と著作権表示は [`THIRD_PARTY_LICENSES`](./THIRD_PARTY_LICENSES) に収録され、`.app` バンドル内の `Contents/Resources/THIRD_PARTY_LICENSES` にも同梱されます。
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
