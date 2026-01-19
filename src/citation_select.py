"""
重要引用選別モジュール

依存: google-genai
"""

from google import genai
from dataclasses import dataclass
import json


@dataclass
class ImportantCitation:
    title: str
    arxiv_id: str | None
    reason: str


PROMPT_TEMPLATE = """以下の論文情報と参考文献リストを分析し、最も重要な先行研究を{n}件選んでください。

# 対象論文
タイトル: {title}
要旨: {abstract}

# 参考文献リスト
{references}

# 出力形式
以下のJSON形式で出力してください。説明文は日本語で書いてください。
```json
[
  {{
    "title": "論文タイトル",
    "arxiv_id": "arXiv ID (あれば、なければnull)",
    "reason": "重要な理由（手法の基盤、評価指標の出典、重要な定義など）"
  }}
]
```

重要な先行研究のみをJSON形式で出力してください。"""


def select_important_citations(
    title: str,
    abstract: str,
    references: list[dict],
    n: int = 5,
    api_key: str = None,
) -> list[ImportantCitation]:
    """
    Gemini Flashを使用して重要な引用を選別

    Args:
        title: 論文タイトル
        abstract: 論文要旨
        references: 参考文献リスト
        n: 選別する件数
        api_key: Gemini API key

    Returns:
        list[ImportantCitation]: 重要引用リスト
    """
    client = genai.Client(api_key=api_key)

    # 参考文献をテキスト化
    refs_text = "\n".join([
        f"- {r.get('title', '')} ({r.get('year', 'N/A')}) [arXiv:{r.get('arxiv_id', 'N/A')}]"
        for r in references
    ])

    prompt = PROMPT_TEMPLATE.format(
        n=n,
        title=title,
        abstract=abstract,
        references=refs_text,
    )

    response = client.models.generate_content(
        model="gemini-2.0-flash",
        contents=prompt,
    )

    # JSONを抽出してパース
    text = response.text
    json_start = text.find("[")
    json_end = text.rfind("]") + 1
    if json_start == -1 or json_end == 0:
        raise ValueError("LLM response does not contain valid JSON array")

    data = json.loads(text[json_start:json_end])

    return [
        ImportantCitation(
            title=item["title"],
            arxiv_id=item.get("arxiv_id"),
            reason=item["reason"],
        )
        for item in data
    ]
