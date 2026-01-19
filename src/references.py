"""
参考文献抽出モジュール

依存: requests
API: Semantic Scholar Academic Graph API
ドキュメント: https://api.semanticscholar.org/api-docs/
"""

import requests
from dataclasses import dataclass

BASE_URL = "https://api.semanticscholar.org/graph/v1"

# Semantic Scholar APIのレート制限対策
S2_API_DELAY = 1.0  # 認証なしの場合は控えめに


@dataclass
class Reference:
    title: str
    arxiv_id: str | None
    doi: str | None
    authors: list[str]
    year: int | None


def get_paper_id(arxiv_id: str) -> str | None:
    """
    arXiv IDからSemantic Scholar Paper IDを取得

    Args:
        arxiv_id: arXiv ID

    Returns:
        str | None: Semantic Scholar Paper ID、見つからない場合はNone
    """
    # バージョン番号を除去（Semantic Scholarはバージョンなしで検索）
    import re
    if re.match(r'^\d{4}\.\d+', arxiv_id):
        base_id = arxiv_id.split("v")[0]
    else:
        base_id = arxiv_id

    url = f"{BASE_URL}/paper/arXiv:{base_id}"
    params = {"fields": "paperId"}

    response = requests.get(url, params=params, timeout=30)
    if response.status_code == 404:
        return None
    response.raise_for_status()

    return response.json().get("paperId")


def fetch_references(paper_id: str, limit: int = 100) -> list[Reference]:
    """
    Semantic Scholar APIから参考文献を取得

    Args:
        paper_id: Semantic Scholar Paper ID
        limit: 取得件数上限

    Returns:
        list[Reference]: 参考文献リスト
    """
    url = f"{BASE_URL}/paper/{paper_id}/references"
    params = {
        "fields": "title,authors,year,externalIds",
        "limit": limit,
    }

    response = requests.get(url, params=params, timeout=30)
    response.raise_for_status()

    references = []
    for item in response.json().get("data", []):
        cited = item.get("citedPaper", {})
        if not cited.get("title"):
            continue

        external_ids = cited.get("externalIds", {})
        references.append(Reference(
            title=cited.get("title", ""),
            arxiv_id=external_ids.get("ArXiv"),
            doi=external_ids.get("DOI"),
            authors=[a.get("name", "") for a in cited.get("authors", [])],
            year=cited.get("year"),
        ))

    return references
