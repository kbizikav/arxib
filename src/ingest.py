"""
論文取り込みモジュール

依存: arxiv, requests, beautifulsoup4, lxml, markdownify
"""

import re
import arxiv
import requests
from bs4 import BeautifulSoup
from markdownify import markdownify as md
from dataclasses import dataclass
from datetime import datetime

# arXiv APIのレート制限対策（3秒推奨）
ARXIV_API_DELAY = 3.0


@dataclass
class Paper:
    arxiv_id: str
    title: str
    authors: list[str]
    abstract: str
    published: datetime
    categories: list[str]


@dataclass
class HtmlResult:
    html: str
    source: str  # "arxiv" or "ar5iv"
    url: str


def parse_arxiv_id(input_str: str) -> str:
    """
    様々な形式のarXiv ID入力を正規化

    対応形式:
        - 2401.12345
        - 2401.12345v1
        - https://arxiv.org/abs/2401.12345
        - https://arxiv.org/html/2401.12345v1
        - arXiv:2401.12345
        - hep-th/9901001 (古い形式)

    Returns:
        str: 正規化されたarXiv ID (例: "2401.12345v1", "hep-th/9901001")
    """
    s = input_str.strip()

    # URL形式: https://arxiv.org/abs/... or https://arxiv.org/html/...
    url_match = re.search(r'arxiv\.org/(?:abs|html|pdf)/(.+?)(?:\.pdf)?$', s)
    if url_match:
        return url_match.group(1)

    # arXiv:プレフィックス形式
    if s.lower().startswith('arxiv:'):
        return s[6:]

    # そのまま返す (bare ID または 古い形式)
    return s


def fetch_metadata(arxiv_id: str) -> Paper:
    """
    arXiv APIからメタデータを取得

    Args:
        arxiv_id: arXiv ID (例: "2401.12345" または "2401.12345v1")

    Returns:
        Paper: 論文メタデータ

    Raises:
        StopIteration: 論文が見つからない場合
    """
    client = arxiv.Client()
    search = arxiv.Search(id_list=[arxiv_id])
    result = next(client.results(search))

    return Paper(
        arxiv_id=result.entry_id.split("/")[-1],  # URLからID抽出
        title=result.title,
        authors=[a.name for a in result.authors],
        abstract=result.summary,
        published=result.published,
        categories=result.categories,
    )


def fetch_html(arxiv_id: str) -> HtmlResult:
    """
    HTML版論文を取得（arXiv公式 → ar5iv の順で試行）

    Args:
        arxiv_id: arXiv ID

    Returns:
        HtmlResult: HTML文字列とソース情報

    Raises:
        Exception: 両方のソースで取得失敗時
    """
    # バージョン付きIDをそのまま使用（arXiv公式はバージョン対応）
    # ar5ivはバージョンなしのみ対応

    # 古い形式（hep-th/9901001）のバージョン除去は不要
    if re.match(r'^\d{4}\.\d+', arxiv_id):
        base_id = arxiv_id.split("v")[0]
    else:
        base_id = arxiv_id

    sources = [
        ("arxiv", f"https://arxiv.org/html/{arxiv_id}"),
        ("ar5iv", f"https://ar5iv.labs.arxiv.org/html/{base_id}"),
    ]

    errors = []
    for source_name, url in sources:
        try:
            response = requests.get(url, timeout=60)
            response.raise_for_status()
            return HtmlResult(html=response.text, source=source_name, url=url)
        except Exception as e:
            errors.append(f"{source_name}: {e}")

    raise Exception(f"Failed to fetch HTML from all sources: {'; '.join(errors)}")


def convert_to_markdown(html: str) -> str:
    """
    HTMLをMarkdownに変換

    Args:
        html: HTML文字列

    Returns:
        str: Markdown形式のテキスト
    """
    soup = BeautifulSoup(html, "lxml")

    # 不要な要素を除去
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()

    # 本文部分を取得（articleタグがあればそれを使う）
    article = soup.find("article")
    if article:
        content = str(article)
    else:
        body = soup.find("body")
        content = str(body) if body else str(soup)

    # Markdownに変換
    markdown = md(content, heading_style="ATX", strip=["a"])

    # 余分な空行を整理
    markdown = re.sub(r'\n{3,}', '\n\n', markdown)

    return markdown.strip()
