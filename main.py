#!/usr/bin/env python3
"""
papers-bot: arXiv論文管理CLIツール

Usage:
    python main.py ingest <arxiv_id>
    python main.py refs <arxiv_id> [--select-important]
    python main.py ingest-important <arxiv_id>
"""

import argparse
import json
import sys
from time import sleep

from src import ingest, references, citation_select, storage, config


def cmd_ingest(args):
    """論文を取り込む"""
    arxiv_id = ingest.parse_arxiv_id(args.arxiv_id)

    # 既に取り込み済みの場合はスキップ
    if storage.is_ingested(arxiv_id) and not args.force:
        print(f"Already ingested: {arxiv_id}")
        print(f"Use --force to re-ingest.")
        return

    print(f"Fetching metadata for {arxiv_id}...")
    try:
        paper = ingest.fetch_metadata(arxiv_id)
    except StopIteration:
        print(f"Error: Paper not found on arXiv: {arxiv_id}")
        sys.exit(1)

    print(f"Fetching HTML (trying arxiv.org/html → ar5iv)...")
    html_result = None
    text = None
    try:
        html_result = ingest.fetch_html(arxiv_id)
        text = ingest.extract_text(html_result.html)
        print(f"  HTML fetched from: {html_result.source}")
    except Exception as e:
        print(f"Warning: Failed to fetch HTML: {e}")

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
    print(f"Saved to: {storage.get_paper_dir(arxiv_id)}")


def cmd_refs(args):
    """参考文献を抽出"""
    arxiv_id = ingest.parse_arxiv_id(args.arxiv_id)

    # メタデータが取り込み済みか確認
    metadata = storage.load_metadata(arxiv_id)
    if not metadata:
        print(f"Warning: Paper not ingested yet. Run 'ingest' first for better results.")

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
    if args.select_important:
        if not config.GEMINI_API_KEY:
            print("Warning: GEMINI_API_KEY not set. Skipping important citation selection.")
        elif not metadata:
            print("Warning: No metadata found. Skipping important citation selection.")
        else:
            print(f"Selecting {args.top_n} important citations with Gemini...")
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
                print(f"Selected {len(important)} important citations:")
                for i, c in enumerate(important, 1):
                    print(f"  {i}. {c['title'][:60]}...")
                    print(f"     Reason: {c['reason'][:80]}...")
            except Exception as e:
                print(f"Warning: Failed to select important citations: {e}")

    storage.save_references(arxiv_id, refs_dict, important)
    print(f"Done. Saved to: {storage.get_paper_dir(arxiv_id) / 'refs.json'}")


def cmd_ingest_important(args):
    """重要引用として選別された論文を取り込む"""
    arxiv_id = ingest.parse_arxiv_id(args.arxiv_id)

    refs_path = storage.get_paper_dir(arxiv_id) / "refs.json"
    if not refs_path.exists():
        print(f"Error: No refs.json found. Run 'refs --select-important' first.")
        sys.exit(1)

    refs_data = json.loads(refs_path.read_text())
    important = refs_data.get("important_citations", [])

    if not important:
        print("No important citations found. Run 'refs --select-important' first.")
        return

    print(f"Found {len(important)} important citations to ingest.")

    for i, citation in enumerate(important, 1):
        cite_arxiv_id = citation.get("arxiv_id")
        if not cite_arxiv_id:
            print(f"\n[{i}/{len(important)}] Skipping (no arXiv ID): {citation.get('title', 'Unknown')[:60]}...")
            continue

        if storage.is_ingested(cite_arxiv_id) and not args.force:
            print(f"\n[{i}/{len(important)}] Already ingested: {cite_arxiv_id}")
            continue

        print(f"\n[{i}/{len(important)}] Ingesting: {cite_arxiv_id}")
        try:
            paper = ingest.fetch_metadata(cite_arxiv_id)

            html_result = None
            text = None
            try:
                html_result = ingest.fetch_html(cite_arxiv_id)
                text = ingest.extract_text(html_result.html)
                print(f"  HTML fetched from: {html_result.source}")
            except Exception as e:
                print(f"  Warning: Failed to fetch HTML: {e}")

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

            print(f"  Done: {paper.title[:60]}...")
        except StopIteration:
            print(f"  Error: Paper not found on arXiv")
        except Exception as e:
            print(f"  Error: {e}")

        # レート制限対策
        if i < len(important):
            sleep(ingest.ARXIV_API_DELAY)

    print("\nAll done!")


def cmd_list(args):
    """取り込み済み論文を一覧表示"""
    papers_dir = config.DATA_DIR
    if not papers_dir.exists():
        print("No papers ingested yet.")
        return

    papers = []
    for paper_dir in papers_dir.iterdir():
        if not paper_dir.is_dir():
            continue
        metadata_path = paper_dir / "metadata.json"
        if metadata_path.exists():
            metadata = json.loads(metadata_path.read_text())
            papers.append(metadata)

    if not papers:
        print("No papers ingested yet.")
        return

    # 取り込み日時でソート
    papers.sort(key=lambda x: x.get("ingested_at", ""), reverse=True)

    print(f"Found {len(papers)} papers:\n")
    for p in papers:
        title = p.get("title", "Unknown")[:70]
        arxiv_id = p.get("arxiv_id", "Unknown")
        html_source = p.get("html_source", "none")
        print(f"  {arxiv_id} [{html_source}]")
        print(f"    {title}...")
        print()


def main():
    parser = argparse.ArgumentParser(
        description="papers-bot: arXiv論文管理CLIツール",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py ingest 2401.12345
  python main.py ingest https://arxiv.org/abs/2401.12345
  python main.py refs 2401.12345 --select-important
  python main.py ingest-important 2401.12345
  python main.py list
        """,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # ingest コマンド
    p_ingest = subparsers.add_parser("ingest", help="論文を取り込む")
    p_ingest.add_argument("arxiv_id", help="arXiv ID or URL")
    p_ingest.add_argument("-f", "--force", action="store_true", help="強制的に再取得")
    p_ingest.set_defaults(func=cmd_ingest)

    # refs コマンド
    p_refs = subparsers.add_parser("refs", help="参考文献を抽出")
    p_refs.add_argument("arxiv_id", help="arXiv ID or URL")
    p_refs.add_argument("--limit", type=int, default=100, help="取得件数上限 (default: 100)")
    p_refs.add_argument("--select-important", action="store_true", help="重要引用をLLMで選別")
    p_refs.add_argument("--top-n", type=int, default=5, help="重要引用の件数 (default: 5)")
    p_refs.set_defaults(func=cmd_refs)

    # ingest-important コマンド
    p_imp = subparsers.add_parser("ingest-important", help="重要引用を取り込む")
    p_imp.add_argument("arxiv_id", help="起点となる論文のarXiv ID or URL")
    p_imp.add_argument("-f", "--force", action="store_true", help="強制的に再取得")
    p_imp.set_defaults(func=cmd_ingest_important)

    # list コマンド
    p_list = subparsers.add_parser("list", help="取り込み済み論文を一覧表示")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
