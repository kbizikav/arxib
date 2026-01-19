# Detailed Design Document: arXiv Paper Management & Analysis System

## Investigation Summary

### Available Tools & APIs

| Purpose | Tool/API | Notes |
|---------|----------|-------|
| arXiv metadata retrieval | [arxiv.py](https://github.com/lukasschwab/arxiv.py) v2.4.0 | Official Python wrapper. Supports metadata, PDF, and source download |
| HTML paper retrieval | arXiv official HTML + ar5iv | 1. `arxiv.org/html/{id}` (official, for newer papers) 2. `ar5iv.labs.arxiv.org/html/{id}` (fallback) |
| Reference/citation retrieval | [Semantic Scholar API](https://api.semanticscholar.org/api-docs/) | arXiv API doesn't provide references, so this is used instead |
| HTML parsing | [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/bs4/doc/) + lxml | Used for text extraction |
| LLM (large context) | [Google GenAI SDK](https://github.com/googleapis/python-genai) | Gemini Flash: 1 million tokens supported |

### Important Constraints

- **arXiv API does not provide reference information** → Need to use Semantic Scholar API
- **HTML version availability**:
  - arXiv official HTML (`arxiv.org/html/`) - Supports papers from December 2023 onwards, backfill in progress
  - ar5iv (`ar5iv.labs.arxiv.org/html/`) - Snapshot until December 2025, about 25% have conversion errors
  - Some papers fail on both sources
- **Semantic Scholar API rate limits** → 1000 req/s (shared) without auth, 1 req/s (dedicated) with API key

---

## Architecture

```
┌─────────────────────────────────────────────────────────────────┐
│                          main.py (CLI)                          │
└─────────────────────────────────────────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        ▼                       ▼                       ▼
┌───────────────┐    ┌───────────────────┐    ┌───────────────────┐
│   ingest.py   │    │   references.py   │    │ citation_select.py│
│ (Paper Ingest)│    │ (Ref Extraction)  │    │ (Citation Select) │
└───────────────┘    └───────────────────┘    └───────────────────┘
        │                       │                       │
        ▼                       ▼                       ▼
┌───────────────────────────────────────────────────────────────┐
│                        storage.py                              │
│              (Local File Storage & Metadata Management)        │
└───────────────────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────┐
│                    data/papers/{arxiv_id}/                     │
│      metadata.json | original.html | text.txt | refs.json     │
└───────────────────────────────────────────────────────────────┘
```

---

## Directory Structure

```
papers-bot/
├── src/
│   ├── __init__.py
│   ├── ingest.py           # Paper ingestion
│   ├── references.py       # Reference extraction (Semantic Scholar API)
│   ├── citation_select.py  # Important citation selection (Gemini Flash)
│   ├── storage.py          # Storage management
│   └── config.py           # Configuration & constants
├── data/
│   └── papers/             # Paper storage (gitignore)
├── requirements.txt
├── main.py                 # CLI entry point
└── .env                    # API keys (gitignore)
```

---

## Data Model

### metadata.json
```json
{
  "arxiv_id": "2401.12345",
  "title": "Paper Title",
  "authors": ["Author One", "Author Two"],
  "abstract": "...",
  "published": "2024-01-15T00:00:00Z",
  "categories": ["cs.CL", "cs.AI"],
  "arxiv_url": "https://arxiv.org/abs/2401.12345",
  "html_url": "https://arxiv.org/html/2401.12345",
  "html_source": "arxiv",
  "ingested_at": "2025-01-20T12:00:00Z"
}
```

### refs.json
```json
{
  "arxiv_id": "2401.12345",
  "references": [
    {
      "title": "Referenced Paper Title",
      "arxiv_id": "2301.98765",
      "doi": "10.1234/...",
      "authors": ["..."],
      "year": 2023,
      "is_important": true,
      "importance_reason": "Foundational paper for the method"
    }
  ],
  "extracted_at": "2025-01-20T12:00:00Z"
}
```

---

## Module Detailed Design

### 1. ingest.py - Paper Ingestion

```python
"""
Paper Ingestion Module

Dependencies: arxiv, requests, beautifulsoup4, lxml
"""

import re
import arxiv
import requests
from bs4 import BeautifulSoup
from dataclasses import dataclass
from datetime import datetime
from time import sleep

# arXiv API rate limit countermeasure (3 seconds recommended)
ARXIV_API_DELAY = 3.0

@dataclass
class Paper:
    arxiv_id: str
    title: str
    authors: list[str]
    abstract: str
    published: datetime
    categories: list[str]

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
        StopIteration: When paper is not found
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

@dataclass
class HtmlResult:
    html: str
    source: str  # "arxiv" or "ar5iv"
    url: str

def fetch_html(arxiv_id: str) -> HtmlResult:
    """
    Fetch HTML version of paper (try arXiv official → ar5iv in order)

    Args:
        arxiv_id: arXiv ID

    Returns:
        HtmlResult: HTML string and source information

    Raises:
        Exception: When fetch fails from all sources
    """
    # Use versioned ID as-is (arXiv official supports versions)
    # ar5iv only supports versionless

    sources = [
        ("arxiv", f"https://arxiv.org/html/{arxiv_id}"),
        ("ar5iv", f"https://ar5iv.labs.arxiv.org/html/{arxiv_id.split('v')[0]}"),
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

def extract_text(html: str) -> str:
    """
    Extract body text from HTML

    Args:
        html: HTML string

    Returns:
        str: Extracted plain text
    """
    soup = BeautifulSoup(html, "lxml")

    # Remove unnecessary elements
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()

    # Extract text
    text = soup.get_text(separator="\n", strip=True)
    return text
```

### 2. references.py - Reference Extraction

```python
"""
Reference Extraction Module

Dependencies: requests
API: Semantic Scholar Academic Graph API
Documentation: https://api.semanticscholar.org/api-docs/
"""

import requests
from dataclasses import dataclass
from time import sleep

BASE_URL = "https://api.semanticscholar.org/graph/v1"

# Semantic Scholar API rate limit countermeasure
S2_API_DELAY = 1.0  # Conservative for unauthenticated requests

@dataclass
class Reference:
    title: str
    arxiv_id: str | None
    doi: str | None
    authors: list[str]
    year: int | None

def get_paper_id(arxiv_id: str) -> str | None:
    """
    Get Semantic Scholar Paper ID from arXiv ID

    Args:
        arxiv_id: arXiv ID

    Returns:
        str | None: Semantic Scholar Paper ID, None if not found
    """
    url = f"{BASE_URL}/paper/arXiv:{arxiv_id}"
    params = {"fields": "paperId"}

    response = requests.get(url, params=params, timeout=30)
    if response.status_code == 404:
        return None
    response.raise_for_status()

    return response.json().get("paperId")

def fetch_references(paper_id: str, limit: int = 100) -> list[Reference]:
    """
    Fetch references from Semantic Scholar API

    Args:
        paper_id: Semantic Scholar Paper ID
        limit: Maximum number of items to fetch

    Returns:
        list[Reference]: List of references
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
```

### 3. citation_select.py - Important Citation Selection

```python
"""
Important Citation Selection Module

Dependencies: google-genai
"""

from google import genai
from dataclasses import dataclass
import json

@dataclass
class ImportantCitation:
    title: str
    arxiv_id: str | None
    reason: str

PROMPT_TEMPLATE = """Analyze the following paper information and reference list, and select the {n} most important prior works.

# Target Paper
Title: {title}
Abstract: {abstract}

# Reference List
{references}

# Output Format
Please output in the following JSON format. Write explanations in English.
```json
[
  {{
    "title": "Paper title",
    "arxiv_id": "arXiv ID (if available)",
    "reason": "Importance reason (methodological foundation, evaluation metric source, important definition, etc.)"
  }}
]
```

Output only the important prior works in JSON format."""

def select_important_citations(
    title: str,
    abstract: str,
    references: list[dict],
    n: int = 5,
    api_key: str = None,
) -> list[ImportantCitation]:
    """
    Select important citations using Gemini Flash

    Args:
        title: Paper title
        abstract: Paper abstract
        references: List of references
        n: Number of citations to select
        api_key: Gemini API key

    Returns:
        list[ImportantCitation]: List of important citations
    """
    client = genai.Client(api_key=api_key)

    # Convert references to text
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

    # Extract and parse JSON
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
```

### 4. storage.py - Storage Management

```python
"""
Storage Management Module
"""

import re
import json
from pathlib import Path
from datetime import datetime

DATA_DIR = Path("data/papers")

def normalize_id_for_path(arxiv_id: str) -> str:
    """
    Normalize arXiv ID for filesystem

    - Remove version number
    - Replace slash with underscore (old format: hep-th/9901001 → hep-th_9901001)
    """
    # Remove version number (new format only. Old format doesn't contain v)
    if re.match(r'^\d{4}\.\d+', arxiv_id):
        base_id = arxiv_id.split("v")[0]
    else:
        base_id = arxiv_id

    # Replace slash with underscore
    return base_id.replace("/", "_")

def get_paper_dir(arxiv_id: str) -> Path:
    """Get paper directory path"""
    safe_id = normalize_id_for_path(arxiv_id)
    return DATA_DIR / safe_id

def save_metadata(arxiv_id: str, metadata: dict) -> Path:
    """Save metadata as JSON"""
    paper_dir = get_paper_dir(arxiv_id)
    paper_dir.mkdir(parents=True, exist_ok=True)

    path = paper_dir / "metadata.json"
    metadata["ingested_at"] = datetime.now().isoformat()
    path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
    return path

def save_html(arxiv_id: str, html: str) -> Path:
    """Save HTML"""
    paper_dir = get_paper_dir(arxiv_id)
    paper_dir.mkdir(parents=True, exist_ok=True)

    path = paper_dir / "original.html"
    path.write_text(html)
    return path

def save_text(arxiv_id: str, text: str) -> Path:
    """Save extracted text"""
    paper_dir = get_paper_dir(arxiv_id)
    paper_dir.mkdir(parents=True, exist_ok=True)

    path = paper_dir / "text.txt"
    path.write_text(text)
    return path

def save_references(arxiv_id: str, references: list[dict], important: list[dict] = None) -> Path:
    """Save references"""
    paper_dir = get_paper_dir(arxiv_id)
    paper_dir.mkdir(parents=True, exist_ok=True)

    data = {
        "arxiv_id": arxiv_id,
        "references": references,
        "important_citations": important or [],
        "extracted_at": datetime.now().isoformat(),
    }

    path = paper_dir / "refs.json"
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2))
    return path

def load_metadata(arxiv_id: str) -> dict | None:
    """Load metadata"""
    path = get_paper_dir(arxiv_id) / "metadata.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())

def is_ingested(arxiv_id: str) -> bool:
    """Check if paper is already ingested"""
    return (get_paper_dir(arxiv_id) / "metadata.json").exists()
```

### 5. config.py - Configuration

```python
"""
Configuration Module
"""

import os
from pathlib import Path

# API Keys (from environment variables)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY")  # optional

# Data storage location
DATA_DIR = Path(os.getenv("PAPERS_DATA_DIR", "data/papers"))

# Default settings
DEFAULT_IMPORTANT_CITATIONS_COUNT = 5
DEFAULT_MAX_REFERENCES = 100
```

### 6. main.py - CLI Entry Point

```python
"""
CLI Entry Point
"""

import argparse
import sys
from src import ingest, references, citation_select, storage, config

def cmd_ingest(args):
    """Ingest a paper"""
    arxiv_id = ingest.parse_arxiv_id(args.arxiv_id)

    # Skip if already ingested
    if storage.is_ingested(arxiv_id) and not args.force:
        print(f"Already ingested: {arxiv_id}")
        return

    print(f"Fetching metadata for {arxiv_id}...")
    paper = ingest.fetch_metadata(arxiv_id)

    print(f"Fetching HTML (trying arxiv.org/html → ar5iv)...")
    html_result = None
    try:
        html_result = ingest.fetch_html(arxiv_id)
        text = ingest.extract_text(html_result.html)
        print(f"  HTML fetched from: {html_result.source}")
    except Exception as e:
        print(f"Warning: Failed to fetch HTML: {e}")
        text = None

    print(f"Saving...")
    metadata = {
        "arxiv_id": paper.arxiv_id,
        "title": paper.title,
        "authors": paper.authors,
        "abstract": paper.abstract,
        "published": paper.published.isoformat(),
        "categories": paper.categories,
        "arxiv_url": f"https://arxiv.org/abs/{paper.arxiv_id}",
        "html_url": html_result.url if html_result else None,
        "html_source": html_result.source if html_result else None,
    }
    storage.save_metadata(arxiv_id, metadata)

    if html_result:
        storage.save_html(arxiv_id, html_result.html)
    if text:
        storage.save_text(arxiv_id, text)

    print(f"Done: {paper.title}")

def cmd_refs(args):
    """Extract references"""
    arxiv_id = ingest.parse_arxiv_id(args.arxiv_id)

    print(f"Getting Semantic Scholar paper ID for {arxiv_id}...")
    paper_id = references.get_paper_id(arxiv_id)
    if not paper_id:
        print(f"Warning: Paper not found in Semantic Scholar (may not be indexed yet)")
        print(f"Saving empty references list.")
        storage.save_references(arxiv_id, [], None)
        return

    print(f"Fetching references...")
    refs = references.fetch_references(paper_id, limit=args.limit)
    print(f"Found {len(refs)} references")

    refs_dict = [
        {
            "title": r.title,
            "arxiv_id": r.arxiv_id,
            "doi": r.doi,
            "authors": r.authors,
            "year": r.year,
        }
        for r in refs
    ]

    # Important citation selection
    important = None
    if args.select_important and config.GEMINI_API_KEY:
        print(f"Selecting important citations with Gemini...")
        metadata = storage.load_metadata(arxiv_id)
        if metadata:
            try:
                important_list = citation_select.select_important_citations(
                    title=metadata["title"],
                    abstract=metadata["abstract"],
                    references=refs_dict,
                    n=args.top_n,
                    api_key=config.GEMINI_API_KEY,
                )
                important = [
                    {"title": c.title, "arxiv_id": c.arxiv_id, "reason": c.reason}
                    for c in important_list
                ]
                print(f"Selected {len(important)} important citations")
            except Exception as e:
                print(f"Warning: Failed to select important citations: {e}")

    storage.save_references(arxiv_id, refs_dict, important)
    print("Done")

def cmd_ingest_important(args):
    """Ingest papers selected as important citations"""
    from time import sleep

    arxiv_id = ingest.parse_arxiv_id(args.arxiv_id)

    refs_path = storage.get_paper_dir(arxiv_id) / "refs.json"
    if not refs_path.exists():
        print(f"Error: No refs.json found. Run 'refs' command first.")
        sys.exit(1)

    import json
    refs_data = json.loads(refs_path.read_text())
    important = refs_data.get("important_citations", [])

    for citation in important:
        cite_arxiv_id = citation.get("arxiv_id")
        if not cite_arxiv_id:
            print(f"Skipping (no arXiv ID): {citation.get('title', 'Unknown')}")
            continue

        if storage.is_ingested(cite_arxiv_id) and not args.force:
            print(f"Already ingested: {cite_arxiv_id}")
            continue

        print(f"\nIngesting: {cite_arxiv_id}")
        try:
            # ingest equivalent processing
            paper = ingest.fetch_metadata(cite_arxiv_id)

            html_result = None
            try:
                html_result = ingest.fetch_html(cite_arxiv_id)
                text = ingest.extract_text(html_result.html)
                print(f"  HTML fetched from: {html_result.source}")
            except Exception as e:
                print(f"  Warning: Failed to fetch HTML: {e}")
                text = None

            metadata = {
                "arxiv_id": paper.arxiv_id,
                "title": paper.title,
                "authors": paper.authors,
                "abstract": paper.abstract,
                "published": paper.published.isoformat(),
                "categories": paper.categories,
                "arxiv_url": f"https://arxiv.org/abs/{paper.arxiv_id}",
                "html_url": html_result.url if html_result else None,
                "html_source": html_result.source if html_result else None,
            }
            storage.save_metadata(cite_arxiv_id, metadata)

            if html_result:
                storage.save_html(cite_arxiv_id, html_result.html)
            if text:
                storage.save_text(cite_arxiv_id, text)

            print(f"  Done: {paper.title}")
        except Exception as e:
            print(f"  Error: {e}")

        # Rate limit countermeasure
        sleep(ingest.ARXIV_API_DELAY)

def main():
    parser = argparse.ArgumentParser(description="arXiv Paper Management Tool")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # ingest command
    p_ingest = subparsers.add_parser("ingest", help="Ingest a paper")
    p_ingest.add_argument("arxiv_id", help="arXiv ID (e.g., 2401.12345)")
    p_ingest.add_argument("-f", "--force", action="store_true", help="Force re-fetch")
    p_ingest.set_defaults(func=cmd_ingest)

    # refs command
    p_refs = subparsers.add_parser("refs", help="Extract references")
    p_refs.add_argument("arxiv_id", help="arXiv ID")
    p_refs.add_argument("--limit", type=int, default=100, help="Maximum number of items to fetch")
    p_refs.add_argument("--select-important", action="store_true", help="Select important citations")
    p_refs.add_argument("--top-n", type=int, default=5, help="Number of important citations")
    p_refs.set_defaults(func=cmd_refs)

    # ingest-important command
    p_imp = subparsers.add_parser("ingest-important", help="Ingest important citations")
    p_imp.add_argument("arxiv_id", help="arXiv ID of the source paper")
    p_imp.add_argument("-f", "--force", action="store_true", help="Force re-fetch")
    p_imp.set_defaults(func=cmd_ingest_important)

    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
```

---

## requirements.txt

```
arxiv>=2.4.0
requests>=2.31.0
beautifulsoup4>=4.12.0
lxml>=5.0.0
google-genai>=1.0.0
```

---

## Environment Variables (.env)

```
GEMINI_API_KEY=your_gemini_api_key_here
SEMANTIC_SCHOLAR_API_KEY=your_key_here  # optional, for higher rate limits
```

---

## Usage Examples

```bash
# 1. Ingest a paper
python main.py ingest 2401.12345

# 2. Extract references and select important citations
python main.py refs 2401.12345 --select-important --top-n 5

# 3. Ingest papers selected as important citations
python main.py ingest-important 2401.12345

# 4. QA and idea generation are done with Claude Code
# Read files under data/papers/2401.12345/ and ask Claude Code questions
```

---

## Design Decisions

| Item | Decision |
|------|----------|
| arXiv ID input formats | Support all formats (URL, arXiv:prefix, bare ID, old format) |
| Old ID format storage | Replace `/` with `_` (e.g., `hep-th/9901001` → `hep-th_9901001`) |
| When not in Semantic Scholar | Show warning and save empty refs.json, continue |
| Rate limit countermeasures | arXiv API: 3 second sleep, Semantic Scholar: 1 second sleep |
| Text extraction quality | Degradation in formulas and tables is acceptable (`get_text()` is sufficient) |

---

## Removed Features (for minimum configuration)

The following features from plan.md are excluded from the minimum configuration:

1. **HTML Layout Correction (by LLM)** - arXiv official HTML and ar5iv HTML are already provided in readable format, additional LLM correction is unnecessary
2. **Cross-reference Links** - Local filesystem paths are sufficient. Explicit link management adds complexity
3. **Rule-based Fallback** - Fallback on LLM failure adds excessive complexity. Just retry if it fails
4. **Built-in QA & Idea Generation** - Claude Code itself provides this function. Just read saved text and ask questions

## HTML Retrieval Priority

1. **arXiv official HTML** (`https://arxiv.org/html/{arxiv_id}`) - Supports papers from December 2023 onwards, version specification available
2. **ar5iv** (`https://ar5iv.labs.arxiv.org/html/{arxiv_id}`) - Supports older papers, snapshot until December 2025

Newer papers are retrieved from arXiv official, and for older papers not available on arXiv official, fallback to ar5iv.

---

## Reference Links from Investigation

- [arxiv.py (PyPI)](https://pypi.org/project/arxiv/)
- [arxiv.py (GitHub)](https://github.com/lukasschwab/arxiv.py)
- [ar5iv](https://ar5iv.labs.arxiv.org/)
- [arXiv HTML papers](https://info.arxiv.org/about/accessible_HTML.html)
- [Semantic Scholar API Docs](https://api.semanticscholar.org/api-docs/)
- [Google GenAI SDK](https://github.com/googleapis/python-genai)
- [BeautifulSoup Documentation](https://www.crummy.com/software/BeautifulSoup/bs4/doc/)
