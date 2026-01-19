"""
重要引用選別モジュール（Google Search grounding版）

依存: google-genai
"""

from google import genai
from google.genai.types import GenerateContentConfig, GoogleSearch, Tool
from dataclasses import dataclass
import json
import re


@dataclass
class ImportantCitation:
    title: str
    arxiv_id: str | None
    reason: str


PROMPT_TEMPLATE = """以下の論文のMarkdownを読み、この研究にとって最も重要な先行研究を{n}件選んでください。
参考文献セクションから重要な論文を選び、各論文のarXiv IDをGoogle検索で調べてください。

# 論文内容
{markdown}

# 指示
1. 参考文献セクションから、この研究の手法・理論・評価の基盤となる重要な先行研究を{n}件選んでください
2. 各論文について、タイトルと著者名でGoogle検索し、arXiv IDを見つけてください
3. arXivに存在しない論文（会議録のみ、書籍など）はスキップして、別の論文を選んでください

# 出力形式
以下のJSON形式で出力してください。説明文は日本語で書いてください。
```json
[
  {{
    "title": "論文タイトル（原文のまま）",
    "arxiv_id": "XXXX.XXXXX（バージョン番号なし）",
    "reason": "重要な理由（手法の基盤、評価指標の出典、重要な定義など）"
  }}
]
```

arXiv IDが見つかった論文のみをJSON形式で出力してください。"""


def select_important_citations(
    markdown: str,
    n: int = 5,
    api_key: str = None,
) -> list[ImportantCitation]:
    """
    Gemini + Google Search grounding を使用して重要な引用を選別

    Args:
        markdown: 論文のMarkdown全文
        n: 選別する件数
        api_key: Gemini API key

    Returns:
        list[ImportantCitation]: 重要引用リスト（arXiv ID付き）
    """
    client = genai.Client(api_key=api_key)

    # Markdownが長すぎる場合は切り詰め（Gemini制限対策）
    max_chars = 100000
    if len(markdown) > max_chars:
        markdown = markdown[:max_chars] + "\n\n... (truncated)"

    prompt = PROMPT_TEMPLATE.format(n=n, markdown=markdown)

    response = client.models.generate_content(
        model="gemini-2.5-flash",
        contents=prompt,
        config=GenerateContentConfig(
            tools=[Tool(google_search=GoogleSearch())]
        ),
    )

    # JSONを抽出してパース
    text = response.text
    json_start = text.find("[")
    json_end = text.rfind("]") + 1
    if json_start == -1 or json_end == 0:
        raise ValueError("LLM response does not contain valid JSON array")

    data = json.loads(text[json_start:json_end])

    results = []
    for item in data:
        arxiv_id = item.get("arxiv_id")
        # arxiv_idの正規化（バージョン番号除去、余計な文字除去）
        if arxiv_id:
            arxiv_id = arxiv_id.strip()
            # "arXiv:" prefix除去
            if arxiv_id.lower().startswith("arxiv:"):
                arxiv_id = arxiv_id[6:]
            # バージョン番号除去
            if re.match(r'^\d{4}\.\d+', arxiv_id):
                arxiv_id = arxiv_id.split("v")[0]

        results.append(ImportantCitation(
            title=item["title"],
            arxiv_id=arxiv_id,
            reason=item["reason"],
        ))

    return results
