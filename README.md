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
2. Gemini + Google Search で参考文献から重要論文を選別・arXiv ID検索
3. 選別された論文を一括取り込み

**対応する入力形式:**
- `2401.12345` - arXiv ID
- `2401.12345v1` - バージョン付きID
- `https://arxiv.org/abs/2401.12345` - URL
- `arXiv:2401.12345` - prefix付き
- `hep-th/9901001` - 古い形式

**オプション:**
- `--top-n N` - 選別する重要引用の数（デフォルト: 5）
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
│   └── refs.json       # 重要引用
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

## 質問応答・研究アイデア生成（Claude Code連携）

このリポジトリ内で Claude Code を起動すると、`CLAUDE.md` の指示に基づいて論文の検索・QA・研究アイデア生成を自律的に行えます。

```bash
# リポジトリ内でClaude Codeを起動
cd papers-bot
claude

# 質問例
> Transformerの論文について、self-attentionの計算量を説明して
> 取り込み済みの論文を比較して、attention機構の発展を整理して
> この分野で新しい研究アイデアを提案して
```

Claude Code は必要に応じて：
- `data/papers/` 内の論文を検索・参照
- 未取り込みの論文を `python main.py ingest` で自動取得
- 引用関係（`cited_by`, `important_citations`）を辿って関連研究を探索

## 環境変数

| 変数名 | 必須 | 説明 |
|--------|------|------|
| `GEMINI_API_KEY` | Yes | [Google AI Studio](https://aistudio.google.com/apikey)で取得 |

## トラブルシューティング

**HTML取得に失敗する** - 一部の論文はHTML版が未提供。メタデータのみ保存されます。

**arXiv IDが見つからない** - 古い論文やarXivに未登録の論文はスキップされます。
