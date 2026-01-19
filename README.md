# papers-bot

arXiv論文の取り込み・重要先行研究の自動選別・一括取り込みを行うCLIツール。

## クイックスタート

```bash
# 依存パッケージをインストール
pip install -r requirements.txt

# 環境変数を設定
cp .env.example .env
# .env を編集して GEMINI_API_KEY を設定

# 論文を取り込む（重要先行研究も自動で取り込み）
python main.py ingest 2401.12345
```

## 使い方

```bash
python main.py ingest <arxiv_id>
```

これだけで以下を自動実行します：

1. 論文を取り込み（メタデータ・Markdown）
2. Semantic Scholar APIで参考文献を取得
3. Gemini Flashで重要な先行研究を選別
4. 選別された論文を一括取り込み

**対応する入力形式:**
- `2401.12345` - arXiv ID
- `2401.12345v1` - バージョン付きID
- `https://arxiv.org/abs/2401.12345` - URL
- `arXiv:2401.12345` - prefix付き
- `hep-th/9901001` - 古い形式

**オプション:**
- `--top-n N` - 選別する重要引用の数（デフォルト: 5）
- `--limit N` - 参考文献の取得上限（デフォルト: 100）
- `-f, --force` - 既存データを上書き

## その他のコマンド

```bash
# 取り込み済み論文の一覧
python main.py list
```

## データ構造

```
data/papers/
├── 2401.12345/
│   ├── metadata.json   # メタデータ + 参照元情報(cited_by)
│   ├── content.md      # 論文本文（Markdown）
│   └── refs.json       # 参考文献・重要引用
└── ...
```

### metadata.json

```json
{
  "arxiv_id": "1409.0473v7",
  "title": "Neural Machine Translation by Jointly Learning to Align and Translate",
  "authors": ["..."],
  "abstract": "...",
  "cited_by": {
    "arxiv_id": "1706.03762",
    "reason": "アテンションメカニズムを初めて導入した論文..."
  }
}
```

## 質問応答・研究アイデア生成

保存されたファイルを Claude Code で読み込んで行います：

```bash
# 論文について質問
claude "data/papers/2401.12345/content.md を読んで、この論文の主要な貢献を説明して"

# 複数論文を比較
claude "data/papers/ 以下の論文を読んで、手法の違いを比較して"
```

## 環境変数

| 変数名 | 必須 | 説明 |
|--------|------|------|
| `GEMINI_API_KEY` | Yes | [Google AI Studio](https://aistudio.google.com/apikey)で取得 |
| `SEMANTIC_SCHOLAR_API_KEY` | No | 高レート制限用（オプション） |

## トラブルシューティング

**HTML取得に失敗する** - 一部の論文はHTML版が未提供。メタデータのみ保存されます。

**Semantic Scholarで論文が見つからない** - 新しい論文は未インデックスの可能性。数日待って再試行してください。

**レート制限エラー** - 自動リトライしますが、エラーが続く場合は少し待ってから再試行してください。
