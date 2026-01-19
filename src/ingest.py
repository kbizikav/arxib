"""
Paper ingestion module

Dependencies: arxiv, requests, beautifulsoup4, lxml, markdownify
"""

import re
import arxiv
import requests
from bs4 import BeautifulSoup
from markdownify import markdownify as md
from dataclasses import dataclass
from datetime import datetime

# arXiv API rate limit (3 seconds recommended)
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
    Normalize various arXiv ID input formats

    Supported formats:
        - 2401.12345
        - 2401.12345v1
        - https://arxiv.org/abs/2401.12345
        - https://arxiv.org/html/2401.12345v1
        - arXiv:2401.12345
        - hep-th/9901001 (old format)

    Returns:
        str: Normalized arXiv ID (e.g., "2401.12345v1", "hep-th/9901001")
    """
    s = input_str.strip()

    # URL format: https://arxiv.org/abs/... or https://arxiv.org/html/...
    url_match = re.search(r'arxiv\.org/(?:abs|html|pdf)/(.+?)(?:\.pdf)?$', s)
    if url_match:
        return url_match.group(1)

    # arXiv: prefix format
    if s.lower().startswith('arxiv:'):
        return s[6:]

    # Return as-is (bare ID or old format)
    return s


def fetch_metadata(arxiv_id: str) -> Paper:
    """
    Fetch metadata from arXiv API

    Args:
        arxiv_id: arXiv ID (e.g., "2401.12345" or "2401.12345v1")

    Returns:
        Paper: Paper metadata

    Raises:
        StopIteration: If paper not found
    """
    client = arxiv.Client()
    search = arxiv.Search(id_list=[arxiv_id])
    result = next(client.results(search))

    return Paper(
        arxiv_id=result.entry_id.split("/")[-1],  # Extract ID from URL
        title=result.title,
        authors=[a.name for a in result.authors],
        abstract=result.summary,
        published=result.published,
        categories=result.categories,
    )


def fetch_html(arxiv_id: str) -> HtmlResult:
    """
    Fetch HTML version of paper (tries arXiv official first, then ar5iv)

    Args:
        arxiv_id: arXiv ID

    Returns:
        HtmlResult: HTML string and source info

    Raises:
        Exception: If both sources fail
    """
    # Use versioned ID as-is (arXiv official supports versions)
    # ar5iv only supports version-less IDs

    # Old format (hep-th/9901001) doesn't need version removal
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
    Convert HTML to Markdown

    Args:
        html: HTML string

    Returns:
        str: Markdown formatted text
    """
    soup = BeautifulSoup(html, "lxml")

    # Remove unnecessary elements
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()

    # Get main content (use article tag if available)
    article = soup.find("article")
    if article:
        content = str(article)
    else:
        body = soup.find("body")
        content = str(body) if body else str(soup)

    # Convert to Markdown
    markdown = md(content, heading_style="ATX", strip=["a"])

    # Clean up excessive blank lines
    markdown = re.sub(r'\n{3,}', '\n\n', markdown)

    return markdown.strip()


# Markdown validation settings
MIN_TEXT_LENGTH = 1000  # Minimum 1000 characters of text content


def validate_markdown(markdown: str) -> tuple[bool, str]:
    """
    Validate if Markdown content is valid

    Args:
        markdown: Markdown string

    Returns:
        tuple[bool, str]: (is_valid, error_message)
    """
    # Remove image/link markdown syntax to extract text only
    text_only = re.sub(r'!\[.*?\]\(.*?\)', '', markdown)  # Remove images
    text_only = re.sub(r'\[.*?\]\(.*?\)', '', text_only)  # Remove links
    text_only = re.sub(r'[#*_`~\[\](){}|>-]', '', text_only)  # Remove markdown symbols
    text_only = re.sub(r'\s+', ' ', text_only).strip()  # Normalize whitespace

    if len(text_only) < MIN_TEXT_LENGTH:
        return False, f"Text content too short ({len(text_only)} chars, min {MIN_TEXT_LENGTH})"

    return True, ""
