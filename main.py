#!/usr/bin/env python3
"""
papers-bot: arXiv論文管理CLIツール

Usage:
    python main.py ingest <arxiv_id>
    python main.py list
"""

import argparse
import json
import sys
from time import sleep

from src import ingest, references, citation_select, storage, config


def fetch_and_save_paper(arxiv_id: str, force: bool = False, cited_by: dict = None) -> bool:
    """
    論文を取り込んで保存する共通処理

    Args:
        arxiv_id: arXiv ID
        force: 強制的に再取得するか
        cited_by: 参照元情報 {"arxiv_id": "...", "reason": "..."}

    Returns:
        bool: 成功したかどうか
    """
    # 既に取り込み済みの場合はスキップ
    if storage.is_ingested(arxiv_id) and not force:
        print(f"  Already ingested: {arxiv_id}")
        return True

    try:
        paper = ingest.fetch_metadata(arxiv_id)
    except StopIteration:
        print(f"  Error: Paper not found on arXiv: {arxiv_id}")
        return False

    html_result = None
    markdown = None
    try:
        html_result = ingest.fetch_html(arxiv_id)
        markdown = ingest.convert_to_markdown(html_result.html)
        print(f"  HTML: {html_result.source}")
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

    # 重要引用として取り込まれた場合、参照元情報を追加
    if cited_by:
        metadata["cited_by"] = cited_by

    storage.save_metadata(arxiv_id, metadata)

    if markdown:
        storage.save_markdown(arxiv_id, markdown)

    print(f"  Saved: {paper.title[:60]}...")
    return True


def cmd_ingest(args):
    """論文を取り込む（参考文献抽出・重要引用選別・重要論文取り込みも実行）"""
    arxiv_id = ingest.parse_arxiv_id(args.arxiv_id)

    # Step 1: 論文取り込み
    print(f"[Step 1] Ingesting {arxiv_id}...")
    if not fetch_and_save_paper(arxiv_id, args.force):
        sys.exit(1)

    # Step 2: 参考文献抽出
    print(f"\n[Step 2] Fetching references from Semantic Scholar...")

    paper_id = references.get_paper_id(arxiv_id)
    if not paper_id:
        print("  Warning: Paper not found in Semantic Scholar (may not be indexed yet)")
        print("  Skipping reference extraction.")
        storage.save_references(arxiv_id, [], None)
        print(f"\nDone! Saved to: {storage.get_paper_dir(arxiv_id)}")
        return

    refs = references.fetch_references(paper_id, limit=args.limit)
    print(f"  Found {len(refs)} references")

    if not refs:
        storage.save_references(arxiv_id, [], None)
        print(f"\nDone! Saved to: {storage.get_paper_dir(arxiv_id)}")
        return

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

    # Step 3: 重要引用選別
    important = None
    if not config.GEMINI_API_KEY:
        print("\n[Step 3] Skipped (GEMINI_API_KEY not set)")
        storage.save_references(arxiv_id, refs_dict, None)
    else:
        metadata = storage.load_metadata(arxiv_id)
        print(f"\n[Step 3] Selecting {args.top_n} important citations with Gemini...")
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
            print(f"  Selected {len(important)} important citations")
            storage.save_references(arxiv_id, refs_dict, important)
        except Exception as e:
            print(f"  Warning: Failed to select important citations: {e}")
            storage.save_references(arxiv_id, refs_dict, None)
            important = None

    # Step 4: 重要論文の取り込み
    if important:
        # arXiv IDがある論文のみフィルタ
        to_ingest = [c for c in important if c.get("arxiv_id")]
        if to_ingest:
            print(f"\n[Step 4] Ingesting {len(to_ingest)} important papers...")
            for i, citation in enumerate(to_ingest, 1):
                cite_arxiv_id = citation["arxiv_id"]
                print(f"\n  [{i}/{len(to_ingest)}] {cite_arxiv_id}")
                print(f"    Reason: {citation['reason'][:60]}...")

                # 参照元情報を付与して取り込み
                cited_by = {
                    "arxiv_id": arxiv_id,
                    "reason": citation["reason"],
                }
                fetch_and_save_paper(cite_arxiv_id, args.force, cited_by=cited_by)

                # レート制限対策
                if i < len(to_ingest):
                    sleep(ingest.ARXIV_API_DELAY)
        else:
            print(f"\n[Step 4] No important papers with arXiv ID to ingest")
    else:
        print(f"\n[Step 4] Skipped (no important citations selected)")

    print(f"\nDone! All papers saved to: {config.DATA_DIR}")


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
  python main.py list
        """,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # ingest コマンド
    p_ingest = subparsers.add_parser(
        "ingest",
        help="論文を取り込む（参考文献抽出・重要引用選別・重要論文取り込みも実行）"
    )
    p_ingest.add_argument("arxiv_id", help="arXiv ID or URL")
    p_ingest.add_argument("-f", "--force", action="store_true", help="強制的に再取得")
    p_ingest.add_argument("--limit", type=int, default=100, help="参考文献の取得上限 (default: 100)")
    p_ingest.add_argument("--top-n", type=int, default=5, help="重要引用の選別数 (default: 5)")
    p_ingest.set_defaults(func=cmd_ingest)

    # list コマンド
    p_list = subparsers.add_parser("list", help="取り込み済み論文を一覧表示")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
