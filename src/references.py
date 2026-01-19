"""
参考文献抽出モジュール

依存: requests
API: Semantic Scholar Academic Graph API
ドキュメント: https://api.semanticscholar.org/api-docs/
"""

import requests
from dataclasses import dataclass
from time import sleep

BASE_URL = "https://api.semanticscholar.org/graph/v1"

# Semantic Scholar APIのレート制限対策
S2_API_DELAY = 3.0  # 認証なしの場合は控えめに
S2_RETRY_DELAY = 10.0  # 429エラー時のリトライ待機時間
S2_MAX_RETRIES = 3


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

    for attempt in range(S2_MAX_RETRIES):
        response = requests.get(url, params=params, timeout=30)
        if response.status_code == 404:
            return None
        if response.status_code == 429:
            if attempt < S2_MAX_RETRIES - 1:
                print(f"  Rate limited. Waiting {S2_RETRY_DELAY}s before retry...")
                sleep(S2_RETRY_DELAY)
                continue
            else:
                return None  # 最大リトライ回数を超えたらNoneを返す
        response.raise_for_status()
        return response.json().get("paperId")

    return None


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

    for attempt in range(S2_MAX_RETRIES):
        response = requests.get(url, params=params, timeout=30)
        if response.status_code == 429:
            if attempt < S2_MAX_RETRIES - 1:
                print(f"  Rate limited. Waiting {S2_RETRY_DELAY}s before retry...")
                sleep(S2_RETRY_DELAY)
                continue
            else:
                return []  # 最大リトライ回数を超えたら空リストを返す
        response.raise_for_status()
        break
    else:
        return []

    references = []
    for item in response.json().get("data", []):
        cited = item.get("citedPaper", {})
        if not cited or not cited.get("title"):
            continue

        external_ids = cited.get("externalIds") or {}
        references.append(Reference(
            title=cited.get("title", ""),
            arxiv_id=external_ids.get("ArXiv"),
            doi=external_ids.get("DOI"),
            authors=[a.get("name", "") for a in (cited.get("authors") or [])],
            year=cited.get("year"),
        ))

    return references
