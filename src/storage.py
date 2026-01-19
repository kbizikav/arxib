"""
ストレージ管理モジュール
"""

import re
import json
from pathlib import Path
from datetime import datetime

from . import config

DATA_DIR = config.DATA_DIR


def normalize_id_for_path(arxiv_id: str) -> str:
    """
    arXiv IDをファイルシステム用に正規化

    - バージョン番号を除去
    - スラッシュをアンダースコアに置換 (古い形式: hep-th/9901001 → hep-th_9901001)
    """
    # バージョン番号を除去 (新形式のみ。古い形式にはvが含まれない想定)
    if re.match(r'^\d{4}\.\d+', arxiv_id):
        base_id = arxiv_id.split("v")[0]
    else:
        base_id = arxiv_id

    # スラッシュをアンダースコアに置換
    return base_id.replace("/", "_")


def get_paper_dir(arxiv_id: str) -> Path:
    """論文のディレクトリパスを取得"""
    safe_id = normalize_id_for_path(arxiv_id)
    return DATA_DIR / safe_id


def save_metadata(arxiv_id: str, metadata: dict) -> Path:
    """メタデータをJSONとして保存"""
    paper_dir = get_paper_dir(arxiv_id)
    paper_dir.mkdir(parents=True, exist_ok=True)

    path = paper_dir / "metadata.json"
    metadata["ingested_at"] = datetime.now().isoformat()
    path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2))
    return path


def save_html(arxiv_id: str, html: str) -> Path:
    """HTMLを保存"""
    paper_dir = get_paper_dir(arxiv_id)
    paper_dir.mkdir(parents=True, exist_ok=True)

    path = paper_dir / "original.html"
    path.write_text(html)
    return path


def save_text(arxiv_id: str, text: str) -> Path:
    """抽出テキストを保存"""
    paper_dir = get_paper_dir(arxiv_id)
    paper_dir.mkdir(parents=True, exist_ok=True)

    path = paper_dir / "text.txt"
    path.write_text(text)
    return path


def save_references(arxiv_id: str, references: list[dict], important: list[dict] = None) -> Path:
    """参考文献を保存"""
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
    """メタデータを読み込み"""
    path = get_paper_dir(arxiv_id) / "metadata.json"
    if not path.exists():
        return None
    return json.loads(path.read_text())


def is_ingested(arxiv_id: str) -> bool:
    """論文が取り込み済みかどうか"""
    return (get_paper_dir(arxiv_id) / "metadata.json").exists()
