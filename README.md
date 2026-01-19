# papers-bot

arXiv論文の取り込み・参考文献追跡・重要先行研究の選別を行うCLIツール。

## 機能

- **論文取り込み**: arXiv論文のメタデータ・HTML・テキストをローカルに保存
- **参考文献抽出**: Semantic Scholar APIを使って参考文献リストを取得
- **重要引用選別**: Gemini Flashで重要な先行研究を自動選別
- **一括取り込み**: 選別された重要論文を一括で取り込み

## クイックスタート

### 1. インストール

```bash
# リポジトリをクローン
git clone <repository-url>
cd papers-bot

# 依存パッケージをインストール
pip install -r requirements.txt
```

### 2. 環境変数の設定（重要引用選別を使う場合）

```bash
cp .env.example .env
# .env を編集して GEMINI_API_KEY を設定
```

Gemini API Keyは [Google AI Studio](https://aistudio.google.com/apikey) で取得できます。

### 3. 使ってみる

```bash
# 論文を取り込む
python main.py ingest 2401.12345

# URLでも指定可能
python main.py ingest https://arxiv.org/abs/2401.12345

# 参考文献を抽出
python main.py refs 2401.12345

# 重要引用を選別（要GEMINI_API_KEY）
python main.py refs 2401.12345 --select-important

# 重要引用として選別された論文を一括取り込み
python main.py ingest-important 2401.12345

# 取り込み済み論文の一覧
python main.py list
```

## コマンド詳細

### `ingest` - 論文取り込み

```bash
python main.py ingest <arxiv_id> [--force]
```

arXiv論文を取り込み、以下を保存します：
- `metadata.json`: タイトル、著者、要旨などのメタデータ
- `original.html`: HTML版論文（arxiv.org/html または ar5iv から取得）
- `text.txt`: HTMLから抽出したプレーンテキスト

**対応する入力形式:**
- `2401.12345` - arXiv ID
- `2401.12345v1` - バージョン付きID
- `https://arxiv.org/abs/2401.12345` - URL
- `arXiv:2401.12345` - prefix付き
- `hep-th/9901001` - 古い形式

### `refs` - 参考文献抽出

```bash
python main.py refs <arxiv_id> [--select-important] [--top-n 5] [--limit 100]
```

Semantic Scholar APIを使って参考文献を取得し、`refs.json`に保存します。

**オプション:**
- `--select-important`: Gemini Flashで重要な先行研究を選別
- `--top-n N`: 選別する重要引用の数（デフォルト: 5）
- `--limit N`: 取得する参考文献の上限（デフォルト: 100）

### `ingest-important` - 重要引用の一括取り込み

```bash
python main.py ingest-important <arxiv_id> [--force]
```

`refs --select-important` で選別された重要論文を一括で取り込みます。

### `list` - 取り込み済み論文一覧

```bash
python main.py list
```

## データ構造

取り込んだ論文は `data/papers/<arxiv_id>/` に保存されます：

```
data/papers/
└── 2401.12345/
    ├── metadata.json    # メタデータ
    ├── original.html    # HTML版論文
    ├── text.txt         # 抽出テキスト
    └── refs.json        # 参考文献・重要引用
```

### metadata.json の例

```json
{
  "arxiv_id": "2401.12345v1",
  "title": "Paper Title",
  "authors": ["Author One", "Author Two"],
  "abstract": "...",
  "published": "2024-01-15T00:00:00",
  "categories": ["cs.CL", "cs.AI"],
  "arxiv_url": "https://arxiv.org/abs/2401.12345v1",
  "html_url": "https://arxiv.org/html/2401.12345v1",
  "html_source": "arxiv",
  "ingested_at": "2025-01-20T12:00:00"
}
```

## 質問応答・研究アイデア生成

このツールは論文の取り込み・整理までを担当します。

**質問応答や研究アイデア生成は、保存されたファイルを Claude Code で読み込んで行ってください：**

```bash
# Claude Code で質問
claude "data/papers/2401.12345/text.txt を読んで、この論文の主要な貢献を説明して"

# 複数論文を比較
claude "data/papers/ 以下の論文を読んで、手法の違いを比較して"
```

## トラブルシューティング

### HTML取得に失敗する

一部の論文はHTML版が提供されていません。その場合でもメタデータは保存されます。

### Semantic Scholarで論文が見つからない

新しい論文はまだインデックスされていない可能性があります。数日待ってから再試行してください。

### レート制限エラー

連続して多くの論文を取り込むと、APIのレート制限に達する場合があります。自動的に3秒の間隔を空けていますが、エラーが出た場合は少し待ってから再試行してください。

## 環境変数

| 変数名 | 必須 | 説明 |
|--------|------|------|
| `GEMINI_API_KEY` | `--select-important` 使用時 | Gemini API Key |
| `SEMANTIC_SCHOLAR_API_KEY` | No | 高レート制限用（オプション） |
| `PAPERS_DATA_DIR` | No | データ保存先（デフォルト: `data/papers`） |

## ライセンス

MIT
