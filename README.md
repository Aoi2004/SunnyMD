# SunnyMD

SunnyMDは、PDFやOffice文書などのローカルファイルをMarkdownへ変換するWebアプリです。変換エンジンにはMicrosoftの[MarkItDown](https://github.com/microsoft/markitdown)を使用しています。

初期設定では外部AIサービスへ接続せず、アップロードされたファイルは変換処理後に一時領域から削除されます。必要な場合だけ、LLM画像説明、Azure、HackMD、MarkItDownプラグインを個別に有効化できます。

> [!IMPORTANT]
> SunnyMDにはユーザー認証がありません。既定では自分のPCからだけアクセスできる構成です。インターネットへ直接公開しないでください。

## 主な機能

- PDF、DOCX、PPTX、XLSX、CSV、JSON、XML、HTML、TXT、EPUB、ZIP、画像などをMarkdownへ変換
- ファイル選択とドラッグ＆ドロップ
- 変換後Markdownの編集と安全なプレビュー
- クリップボードへのコピーと`.md`ファイルのダウンロード
- HackMDのpersonal workspaceへ非公開ノートを作成
- LLMによる画像説明、Azure Document Intelligence / Content Understanding、プラグインの任意利用
- ファイルサイズ上限、拡張子制限、ランダム一時ファイル名、処理後の自動削除

## 画面の使い方

### 基本的な変換

1. 左側の「ファイルを選択」を押すか、ファイルを枠内へドラッグ＆ドロップします。
2. 選択したファイル名、拡張子、サイズが表示されたことを確認します。
3. 必要な場合だけ「変換オプション」を変更します。通常はすべてOFFのままで構いません。
4. 「Markdownへ変換」を押します。
5. 右側の「Markdown」タブで抽出結果を確認・編集します。
6. 「プレビュー」タブで見出し、表、リストなどの表示を確認します。
7. 「コピー」または「↓ .md」で結果を保存します。

変換中に作られる一時ファイルは、成功・失敗にかかわらず処理終了時に削除されます。元ファイル自体は変更されません。

### 変換オプション

| オプション | 用途 | 外部通信 | 事前設定 |
| --- | --- | --- | --- |
| プラグイン | 導入済みMarkItDownプラグインを利用 | プラグイン次第 | `ENABLE_PLUGINS=true` |
| LLM画像説明 | 文書内の画像をLLMで説明 | あり | `ENABLE_LLM=true`と`OPENAI_API_KEY` |
| Document Intelligence | Azureによる文書解析 | あり | `ENABLE_AZURE=true`とAzure endpoint |
| Content Understanding | Azure Content Understandingを利用 | あり | `ENABLE_AZURE=true`、endpoint、必要に応じてAnalyzer ID |
| 出力ファイル名 | ダウンロードする`.md`の名前を指定 | なし | 不要 |

画面でオプションをONにしても、サーバー側で明示的に許可されていなければ外部機能は実行されません。

### HackMDへ送る

1. あらかじめ[HackMD](https://hackmd.io/)で個人APIトークンを発行します。
2. ルートの`.env`へ`HACKMD_API_TOKEN=...`を設定し、バックエンドを再起動します。
3. ファイルを変換し、結果を必要に応じて編集します。
4. 「HackMDに送る」を押します。
5. タイトル、タグ、送信本文を確認します。
6. 「確認してHackMDに作成」を押し、確認ダイアログを承認します。

作成されるノートは`readPermission=owner`、`writePermission=owner`、`commentPermission=disabled`に固定されます。トークンはバックエンドだけで読み込み、ブラウザには渡しません。

## 必要環境

- Python 3.10以上（3.12推奨）
- Node.js 20以上
- npm

## セットアップ

### 1. リポジトリを取得

```powershell
git clone https://github.com/Aoi2004/SunnyMD.git
cd SunnyMD
```

### 2. バックエンドを準備

Windows PowerShell:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r backend\requirements.txt
Copy-Item .env.example .env
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

macOS / Linux:

```bash
python3 -m venv .venv
./.venv/bin/python -m pip install --upgrade pip
./.venv/bin/python -m pip install -r backend/requirements.txt
cp .env.example .env
PYTHONPATH=backend ./.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

バックエンドは`http://127.0.0.1:8000`で起動します。初回はPDF、Office文書、Azure連携向けの依存パッケージを導入するため、インストールに時間がかかる場合があります。

### 3. フロントエンドを起動

別のターミナルを開きます。

```powershell
cd frontend
npm install
npm run dev
```

ブラウザで`http://localhost:5173`を開きます。開発サーバーは`/api`へのアクセスを`127.0.0.1:8000`へ転送します。

### 4. 次回以降の起動

バックエンド:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload
```

フロントエンド:

```powershell
cd frontend
npm run dev
```

## 設定

`.env.example`を`.env`へコピーし、必要な項目だけ変更します。`.env`はGitの追跡対象外です。

| 環境変数 | 既定値 | 説明 |
| --- | --- | --- |
| `HOST` | `127.0.0.1` | バックエンドのbind先 |
| `PORT` | `8000` | バックエンドのポート |
| `MAX_FILE_SIZE_MB` | `100` | アップロード上限（MB） |
| `TEMP_DIR` | OSの一時領域 | 一時ファイルの保存先 |
| `ALLOWED_ORIGINS` | localhostのVite URL | CORSで許可するフロントエンドURL |
| `HACKMD_API_TOKEN` | 空 | HackMD個人APIトークン |
| `ENABLE_LLM` | `false` | LLM画像説明のサーバー側許可 |
| `OPENAI_API_KEY` | 空 | LLM画像説明用APIキー |
| `ENABLE_PLUGINS` | `false` | MarkItDownプラグインの許可 |
| `ENABLE_AZURE` | `false` | Azure連携の許可 |
| `AZURE_DOCUMENT_INTELLIGENCE_ENDPOINT` | 空 | Document Intelligence endpoint |
| `AZURE_CONTENT_UNDERSTANDING_ENDPOINT` | 空 | Content Understanding endpoint |
| `AZURE_DOCUMENT_INTELLIGENCE_KEY` | 空 | 対応SDKが参照する認証情報 |
| `AZURE_CONTENT_UNDERSTANDING_KEY` | 空 | 対応SDKが参照する認証情報 |
| `ALLOWED_AZURE_ENDPOINT_SUFFIXES` | Azure公式ドメイン | 接続を許可するAzureホスト末尾 |

### Azure連携

Azureを使う場合は`ENABLE_AZURE=true`を設定し、利用する機能のendpointを追加します。endpointはHTTPSかつ、既定では次のAzureドメインだけが許可されます。

- `*.cognitiveservices.azure.com`
- `*.services.ai.azure.com`
- `*.api.cognitive.microsoft.com`

組織固有の正規ホスト名が必要な場合だけ`ALLOWED_AZURE_ENDPOINT_SUFFIXES`へ追加してください。任意ホストを許可するとSSRFの危険が増します。

### LAN内の別端末から使う

1. バックエンドを`--host 0.0.0.0`で起動します。
2. フロントエンドを`npm run dev -- --host 0.0.0.0`で起動します。
3. `.env`の`ALLOWED_ORIGINS`へ実際のフロントエンドURL（例: `http://192.168.1.10:5173`）を追加します。
4. OSファイアウォールは信頼できるプライベートネットワークだけに許可します。

SunnyMDには認証機能がないため、LAN外へポートを公開しないでください。

## 対応API

### `GET /api/health`

稼働状態、MarkItDownの利用可否、最大ファイルサイズ、外部機能の設定状態を返します。秘密値そのものは返しません。

### `POST /api/convert`

`multipart/form-data`で送信します。

- `file`: 変換するファイル
- `options`: `enable_plugins`、`use_llm`、`use_docintel`、`use_cu`、`llm_model`、`llm_prompt`、`cu_analyzer_id`、`output_filename`を含むJSON文字列

レスポンスには`markdown`、`original_filename`、`output_filename`、`elapsed_seconds`、`warnings`が含まれます。APIキーやendpointをリクエストから指定することはできません。

### `POST /api/hackmd/create-note`

JSON bodyへ`title`、`markdown`、`tags`を指定します。成功時は作成した`note_url`だけを返します。

## テストとビルド

バックエンド:

```powershell
$env:PYTHONPATH = "backend"
.\.venv\Scripts\python.exe -m pytest backend\tests
```

フロントエンド:

```powershell
cd frontend
npm run build
```

## トラブルシューティング

### 画面にAPI未設定のお知らせが出る

任意機能が未設定であることを示す案内です。ローカル変換だけを使う場合は設定不要で、お知らせを閉じても問題ありません。

### 「変換に失敗しました」と表示される

- 対応形式か、ファイルが破損していないか確認してください。
- パスワード保護された文書は、先に保護を解除したコピーで試してください。
- スキャンPDFや画像中心の文書は通常のテキスト抽出が難しいため、LLMまたはAzure連携が必要になる場合があります。
- バックエンドを起動したターミナルのログを確認してください。ログを公開する際はファイル名などを必ず伏せてください。

### フロントエンドからバックエンドへ接続できない

- バックエンドが`127.0.0.1:8000`で起動しているか確認します。
- `http://127.0.0.1:8000/api/health`へアクセスできるか確認します。
- LAN利用時は`ALLOWED_ORIGINS`、ファイアウォール、起動時の`--host`を確認します。

### HackMDへ送信できない

- `.env`の`HACKMD_API_TOKEN`が空でないか確認します。
- トークン変更後にバックエンドを再起動します。
- HackMD側でトークンが無効化されていないか確認します。

## セキュリティとプライバシー

- `.env`、ログ、仮想環境、ビルド生成物は`.gitignore`で除外しています。
- 元ファイル名を一時保存名として使用せず、UUIDと検証済み拡張子を使います。
- 一時ディレクトリは処理終了時に削除されます。
- URL入力は受け付けず、MarkItDownの`convert_local()`へ検証済みローカルパスだけを渡します。
- 外部連携はサーバー設定と画面上の選択が両方そろった場合だけ実行されます。
- プレビューは生HTMLを解釈せず、外部画像も自動取得しません。
- 詳細な例外やライブラリ由来の警告をそのままブラウザへ返しません。
- プラグインは独自に外部通信する可能性があります。内容を確認したものだけを導入してください。
- 高圧縮ZIPなど、信頼できないファイルの投入は避けてください。

## 現在の制限

- 単一ファイル変換のみ対応しています。
- 複数ファイルの一括変換とZIPダウンロードは未実装です。
- 高忠実度なレイアウト再現ではなく、構造を保ったテキスト抽出を目的としています。
- ユーザー認証と権限管理は実装していません。
