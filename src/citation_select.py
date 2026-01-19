"""
Important citation selection module (Google Search grounding version)

Dependencies: google-genai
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


PROMPT_TEMPLATE = """Read the following paper's Markdown and select the {n} most important prior works for this research.
Select important papers from the references section and search for each paper's arXiv ID using Google.

# Paper Content
{markdown}

# Instructions
1. From the references section, select {n} important prior works that form the foundation for this research's methods, theory, or evaluation
2. For each paper, search Google using the title and author names to find the arXiv ID
3. Skip papers that don't exist on arXiv (conference-only papers, books, etc.) and select different papers instead

# Output Format
Output in the following JSON format. Write the reason in Japanese.
```json
[
  {{
    "title": "Paper title (as written in original)",
    "arxiv_id": "XXXX.XXXXX (without version number)",
    "reason": "Reason for importance (methodological foundation, evaluation metric source, key definitions, etc.)"
  }}
]
```

Output only papers with found arXiv IDs in JSON format."""


def select_important_citations(
    markdown: str,
    n: int = 5,
    api_key: str = None,
) -> list[ImportantCitation]:
    """
    Select important citations using Gemini + Google Search grounding

    Args:
        markdown: Full paper content in Markdown
        n: Number of citations to select
        api_key: Gemini API key

    Returns:
        list[ImportantCitation]: List of important citations with arXiv IDs
    """
    client = genai.Client(api_key=api_key)

    # Truncate if markdown is too long (Gemini limit)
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

    # Extract and parse JSON
    text = response.text
    json_start = text.find("[")
    json_end = text.rfind("]") + 1
    if json_start == -1 or json_end == 0:
        raise ValueError("LLM response does not contain valid JSON array")

    data = json.loads(text[json_start:json_end])

    results = []
    for item in data:
        arxiv_id = item.get("arxiv_id")
        # Normalize arxiv_id (remove version number, clean up)
        if arxiv_id:
            arxiv_id = arxiv_id.strip()
            # Remove "arXiv:" prefix
            if arxiv_id.lower().startswith("arxiv:"):
                arxiv_id = arxiv_id[6:]
            # Remove version number
            if re.match(r'^\d{4}\.\d+', arxiv_id):
                arxiv_id = arxiv_id.split("v")[0]

        results.append(ImportantCitation(
            title=item["title"],
            arxiv_id=arxiv_id,
            reason=item["reason"],
        ))

    return results
