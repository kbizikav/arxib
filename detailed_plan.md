# 詳細設計書: arXiv論文管理・分析システム

## 調査結果サマリ

### 利用可能なツール・API

| 用途 | ツール/API | 備考 |
|------|-----------|------|
| arXivメタデータ取得 | [arxiv.py](https://github.com/lukasschwab/arxiv.py) v2.4.0 | Python公式ラッパー。メタデータ・PDF・ソースダウンロード対応 |
| HTML版論文取得 | arXiv公式HTML + ar5iv | 1. `arxiv.org/html/{id}` (公式、新しい論文向け) 2. `ar5iv.labs.arxiv.org/html/{id}` (フォールバック) |
| 参考文献・引用取得 | [Semantic Scholar API](https://api.semanticscholar.org/api-docs/) | arXiv APIは参考文献を提供しないためこちらを使用 |
| HTML解析 | [BeautifulSoup](https://www.crummy.com/software/BeautifulSoup/bs4/doc/) + lxml | テキスト抽出に使用 |
| LLM (巨大コンテキスト) | [Google GenAI SDK](https://github.com/googleapis/python-genai) | Gemini Flash: 100万トークン対応 |

### 重要な制約

- **arXiv APIは参考文献情報を提供しない** → Semantic Scholar APIを使用する必要あり
- **HTML版の可用性**:
  - arXiv公式HTML (`arxiv.org/html/`) - 2023年12月以降の新しい論文に対応、バックフィル進行中
  - ar5iv (`ar5iv.labs.arxiv.org/html/`) - 2025年12月までのスナップショット、約25%に変換エラー
  - 両方失敗する論文も存在する
- **Semantic Scholar APIのレート制限** → 認証なしで1000 req/s（共有）、API keyで1 req/s（専用）

---

## アーキテクチャ

```
┌─────────────────────────────────────────────────────────────────┐
│                          main.py (CLI)                          │
└─────────────────────────────────────────────────────────────────┘
                                │
        ┌───────────────────────┼───────────────────────┐
        ▼                       ▼                       ▼
┌───────────────┐    ┌───────────────────┐    ┌───────────────────┐
│   ingest.py   │    │   references.py   │    │ citation_select.py│
│ (論文取り込み) │    │ (参考文献抽出)     │    │ (重要引用選別)     │
└───────────────┘    └───────────────────┘    └───────────────────┘
        │                       │                       │
        ▼                       ▼                       ▼
┌───────────────────────────────────────────────────────────────┐
│                        storage.py                              │
│              (ローカルファイル保存・メタデータ管理)               │
└───────────────────────────────────────────────────────────────┘
        │
        ▼
┌───────────────────────────────────────────────────────────────┐
│                    data/papers/{arxiv_id}/                     │
│      metadata.json | original.html | text.txt | refs.json     │
└───────────────────────────────────────────────────────────────┘
```

---

## ディレクトリ構造

```
papers-bot/
├── src/
│   ├── __init__.py
│   ├── ingest.py           # 論文取り込み
│   ├── references.py       # 参考文献抽出 (Semantic Scholar API)
│   ├── citation_select.py  # 重要引用選別 (Gemini Flash)
│   ├── storage.py          # ストレージ管理
│   └── config.py           # 設定・定数
├── data/
│   └── papers/             # 論文保存先 (gitignore)
├── requirements.txt
├── main.py                 # CLIエントリポイント
└── .env                    # API keys (gitignore)
```

---

## データモデル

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
      "importance_reason": "手法の基盤となる論文"
    }
  ],
  "extracted_at": "2025-01-20T12:00:00Z"
}
```

---

## モジュール詳細設計

### 1. ingest.py - 論文取り込み

```python
"""
論文取り込みモジュール

依存: arxiv, requests, beautifulsoup4, lxml
"""

import re
import arxiv
import requests
from bs4 import BeautifulSoup
from dataclasses import dataclass
from datetime import datetime
from time import sleep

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

@dataclass
class HtmlResult:
    html: str
    source: str  # "arxiv" or "ar5iv"
    url: str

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
    HTMLから本文テキストを抽出

    Args:
        html: HTML文字列

    Returns:
        str: 抽出されたプレーンテキスト
    """
    soup = BeautifulSoup(html, "lxml")

    # 不要な要素を除去
    for tag in soup(["script", "style", "nav", "header", "footer"]):
        tag.decompose()

    # テキスト抽出
    text = soup.get_text(separator="\n", strip=True)
    return text
```

### 2. references.py - 参考文献抽出

```python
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
    url = f"{BASE_URL}/paper/arXiv:{arxiv_id}"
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
```

### 3. citation_select.py - 重要引用選別

```python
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
    "arxiv_id": "arXiv ID (あれば)",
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
```

### 4. storage.py - ストレージ管理

```python
"""
ストレージ管理モジュール
"""

import re
import json
from pathlib import Path
from datetime import datetime

DATA_DIR = Path("data/papers")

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
```

### 5. config.py - 設定

```python
"""
設定モジュール
"""

import os
from pathlib import Path

# API Keys (環境変数から取得)
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
SEMANTIC_SCHOLAR_API_KEY = os.getenv("SEMANTIC_SCHOLAR_API_KEY")  # optional

# データ保存先
DATA_DIR = Path(os.getenv("PAPERS_DATA_DIR", "data/papers"))

# デフォルト設定
DEFAULT_IMPORTANT_CITATIONS_COUNT = 5
DEFAULT_MAX_REFERENCES = 100
```

### 6. main.py - CLIエントリポイント

```python
"""
CLI エントリポイント
"""

import argparse
import sys
from src import ingest, references, citation_select, storage, config

def cmd_ingest(args):
    """論文を取り込む"""
    arxiv_id = ingest.parse_arxiv_id(args.arxiv_id)

    # 既に取り込み済みの場合はスキップ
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
    """参考文献を抽出"""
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

    # 重要引用選別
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
    """重要引用として選別された論文を取り込む"""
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
            # ingest相当の処理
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

        # レート制限対策
        sleep(ingest.ARXIV_API_DELAY)

def main():
    parser = argparse.ArgumentParser(description="arXiv論文管理ツール")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # ingest コマンド
    p_ingest = subparsers.add_parser("ingest", help="論文を取り込む")
    p_ingest.add_argument("arxiv_id", help="arXiv ID (例: 2401.12345)")
    p_ingest.add_argument("-f", "--force", action="store_true", help="強制的に再取得")
    p_ingest.set_defaults(func=cmd_ingest)

    # refs コマンド
    p_refs = subparsers.add_parser("refs", help="参考文献を抽出")
    p_refs.add_argument("arxiv_id", help="arXiv ID")
    p_refs.add_argument("--limit", type=int, default=100, help="取得件数上限")
    p_refs.add_argument("--select-important", action="store_true", help="重要引用を選別")
    p_refs.add_argument("--top-n", type=int, default=5, help="重要引用の件数")
    p_refs.set_defaults(func=cmd_refs)

    # ingest-important コマンド
    p_imp = subparsers.add_parser("ingest-important", help="重要引用を取り込む")
    p_imp.add_argument("arxiv_id", help="起点となる論文のarXiv ID")
    p_imp.add_argument("-f", "--force", action="store_true", help="強制的に再取得")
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

## 環境変数 (.env)

```
GEMINI_API_KEY=your_gemini_api_key_here
SEMANTIC_SCHOLAR_API_KEY=your_key_here  # optional, for higher rate limits
```

---

## 使用例

```bash
# 1. 論文を取り込む
python main.py ingest 2401.12345

# 2. 参考文献を抽出し、重要引用を選別
python main.py refs 2401.12345 --select-important --top-n 5

# 3. 重要引用として選別された論文を取り込む
python main.py ingest-important 2401.12345

# 4. QA・アイデア生成はClaude Codeで実行
# data/papers/2401.12345/ 配下のファイルを読み込んでClaude Codeに質問
```

---

## 設計決定事項

| 項目 | 決定 |
|------|------|
| arXiv ID入力形式 | 全形式対応（URL、arXiv:prefix、bare ID、古い形式） |
| 古いID形式の保存 | `/` を `_` に置換（例: `hep-th/9901001` → `hep-th_9901001`） |
| Semantic Scholar未登録時 | 警告を出して空のrefs.jsonを保存し続行 |
| レート制限対策 | arXiv API: 3秒、Semantic Scholar: 1秒のsleepを挿入 |
| テキスト抽出品質 | 数式やテーブルの劣化は許容（`get_text()`で十分） |

---

## 削除した機能（最小構成のため）

plan.mdにあった以下の機能は最小構成から除外:

1. **HTMLレイアウト修正 (LLMによる)** - arXiv公式HTMLとar5ivのHTMLは既に読みやすい形式で提供されるため、追加のLLM修正は不要
2. **相互参照リンク** - ローカルファイルシステム上のパスで十分。明示的なリンク管理は複雑化の要因
3. **ルールベースフォールバック** - LLM失敗時のフォールバックは過度な複雑化。失敗したら再試行すれば良い
4. **QA・アイデア生成機能の組み込み** - Claude Code自体がこの機能を担う。保存されたテキストを読み込んで質問すれば良い

## HTML取得の優先順位

1. **arXiv公式HTML** (`https://arxiv.org/html/{arxiv_id}`) - 2023年12月以降の論文に対応、バージョン指定可能
2. **ar5iv** (`https://ar5iv.labs.arxiv.org/html/{arxiv_id}`) - 古い論文に対応、2025年12月までのスナップショット

新しい論文はarXiv公式で取得でき、古い論文でarXiv公式にない場合はar5ivにフォールバックする設計。

---

## 調査時の参考リンク

- [arxiv.py (PyPI)](https://pypi.org/project/arxiv/)
- [arxiv.py (GitHub)](https://github.com/lukasschwab/arxiv.py)
- [ar5iv](https://ar5iv.labs.arxiv.org/)
- [arXiv HTML papers](https://info.arxiv.org/about/accessible_HTML.html)
- [Semantic Scholar API Docs](https://api.semanticscholar.org/api-docs/)
- [Google GenAI SDK](https://github.com/googleapis/python-genai)
- [BeautifulSoup Documentation](https://www.crummy.com/software/BeautifulSoup/bs4/doc/)
