"""
Storage management module
"""

import re
import json
from pathlib import Path
from datetime import datetime

from . import config

DATA_DIR = config.DATA_DIR


def normalize_id_for_path(arxiv_id: str) -> str:
    """
    Normalize arXiv ID for filesystem use

    - Remove version number
    - Replace slash with underscore (old format: hep-th/9901001 -> hep-th_9901001)
    """
    # Remove version number (new format only, old format doesn't have 'v')
    if re.match(r'^\d{4}\.\d+', arxiv_id):
        base_id = arxiv_id.split("v")[0]
    else:
        base_id = arxiv_id

    # Replace slash with underscore
    return base_id.replace("/", "_")


def get_paper_dir(arxiv_id: str) -> Path:
    """Get directory path for a paper"""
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


def save_markdown(arxiv_id: str, markdown: str) -> Path:
    """Save Markdown content"""
    paper_dir = get_paper_dir(arxiv_id)
    paper_dir.mkdir(parents=True, exist_ok=True)

    path = paper_dir / "content.md"
    path.write_text(markdown)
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
