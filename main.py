#!/usr/bin/env python3
"""
papers-bot: arXiv paper management CLI tool

Usage:
    python main.py ingest <arxiv_id>
    python main.py list
"""

import argparse
import json
import sys
from time import sleep

from src import ingest, citation_select, storage, config


def fetch_and_save_paper(arxiv_id: str, force: bool = False, cited_by: dict = None) -> bool:
    """
    Fetch and save a paper (common processing)

    Args:
        arxiv_id: arXiv ID
        force: Force re-fetch
        cited_by: Citation source info {"arxiv_id": "...", "reason": "..."}

    Returns:
        bool: Success or failure
    """
    # Validate arXiv ID format
    is_valid, error_msg = ingest.validate_arxiv_id(arxiv_id)
    if not is_valid:
        print(f"  Error: {error_msg}")
        return False

    # Skip if already ingested
    if storage.is_ingested(arxiv_id) and not force:
        print(f"  Already ingested: {arxiv_id}")
        return True

    try:
        paper = ingest.fetch_metadata(arxiv_id)
    except StopIteration:
        print(f"  Error: Paper not found on arXiv: {arxiv_id}")
        return False
    except Exception as e:
        print(f"  Error: Failed to fetch metadata: {e}")
        return False

    html_result = None
    markdown = None
    content_source = None
    try:
        html_result = ingest.fetch_html(arxiv_id)
        markdown = ingest.convert_to_markdown(html_result.html)
        # Validate Markdown quality
        is_valid, error_msg = ingest.validate_markdown(markdown)
        if not is_valid:
            print(f"  Warning: Invalid Markdown content ({error_msg})")
            markdown = None  # Try fallback
        else:
            content_source = f"HTML ({html_result.source})"
    except Exception as e:
        print(f"  Warning: Failed to fetch HTML: {e}")

    # Fallback: fetch abstract page if HTML failed
    if markdown is None:
        try:
            markdown = ingest.fetch_abstract_page(arxiv_id)
            content_source = "abstract"
            print(f"  Fallback: Using abstract page")
        except Exception as e:
            print(f"  Warning: Fallback also failed: {e}")

    if content_source:
        print(f"  Content: {content_source}")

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
        "content_source": content_source,
    }

    # Add citation source info if ingested as important citation
    if cited_by:
        metadata["cited_by"] = cited_by

    storage.save_metadata(arxiv_id, metadata)

    if markdown:
        storage.save_markdown(arxiv_id, markdown)

    print(f"  Saved: {paper.title[:60]}...")
    return True


def cmd_ingest(args):
    """Ingest a paper (also runs important citation selection and ingestion)"""
    arxiv_id = ingest.parse_arxiv_id(args.arxiv_id)

    # Step 1: Ingest paper
    print(f"[Step 1] Ingesting {arxiv_id}...")
    if not fetch_and_save_paper(arxiv_id, args.force):
        sys.exit(1)

    # Step 2: Important citation selection (Gemini + Google Search)
    if not config.GEMINI_API_KEY:
        print("\n[Step 2] Skipped (GEMINI_API_KEY not set)")
        print(f"\nDone! Saved to: {storage.get_paper_dir(arxiv_id)}")
        return

    # Load Markdown
    paper_dir = storage.get_paper_dir(arxiv_id)
    markdown_path = paper_dir / "content.md"
    if not markdown_path.exists():
        print("\n[Step 2] Skipped (no Markdown content)")
        print(f"\nDone! Saved to: {paper_dir}")
        return

    markdown = markdown_path.read_text()

    print(f"\n[Step 2] Selecting {args.top_n} important citations with Gemini + Google Search...")
    try:
        important_list = citation_select.select_important_citations(
            markdown=markdown,
            n=args.top_n,
            api_key=config.GEMINI_API_KEY,
        )
        important = [
            {"title": c.title, "arxiv_id": c.arxiv_id, "reason": c.reason}
            for c in important_list
        ]
        print(f"  Selected {len(important)} important citations with arXiv IDs")

        # Save to refs.json (references empty, important_citations only)
        storage.save_references(arxiv_id, [], important)

    except Exception as e:
        print(f"  Warning: Failed to select important citations: {e}")
        print(f"\nDone! Saved to: {paper_dir}")
        return

    # Step 3: Ingest important papers
    if important:
        # Filter papers with arXiv IDs
        to_ingest = [c for c in important if c.get("arxiv_id")]
        if to_ingest:
            print(f"\n[Step 3] Ingesting {len(to_ingest)} important papers...")
            success_count = 0
            failed_ids = []
            for i, citation in enumerate(to_ingest, 1):
                cite_arxiv_id = citation["arxiv_id"]
                print(f"\n  [{i}/{len(to_ingest)}] {cite_arxiv_id}")
                print(f"    Reason: {citation['reason'][:60]}...")

                # Ingest with citation source info
                cited_by = {
                    "arxiv_id": arxiv_id,
                    "reason": citation["reason"],
                }
                try:
                    if fetch_and_save_paper(cite_arxiv_id, args.force, cited_by=cited_by):
                        success_count += 1
                    else:
                        failed_ids.append(cite_arxiv_id)
                except Exception as e:
                    print(f"    Error: {e}")
                    failed_ids.append(cite_arxiv_id)

                # Rate limit protection
                if i < len(to_ingest):
                    sleep(config.ARXIV_API_DELAY)

            # Summary
            if failed_ids:
                print(f"\n  Summary: {success_count}/{len(to_ingest)} papers ingested")
                print(f"  Failed: {', '.join(failed_ids)}")
        else:
            print(f"\n[Step 3] No important papers with arXiv ID to ingest")
    else:
        print(f"\n[Step 3] Skipped (no important citations selected)")

    print(f"\nDone! All papers saved to: {config.DATA_DIR}")


def cmd_list(args):
    """List ingested papers"""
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

    # Sort by ingestion time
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
        description="papers-bot: arXiv paper management CLI tool",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py ingest 2401.12345
  python main.py ingest https://arxiv.org/abs/2401.12345
  python main.py list
        """,
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # ingest command
    p_ingest = subparsers.add_parser(
        "ingest",
        help="Ingest a paper (also runs important citation selection and ingestion)"
    )
    p_ingest.add_argument("arxiv_id", help="arXiv ID or URL")
    p_ingest.add_argument("-f", "--force", action="store_true", help="Force re-fetch")
    p_ingest.add_argument("--top-n", type=int, default=5, help="Number of important citations to select (default: 5)")
    p_ingest.set_defaults(func=cmd_ingest)

    # list command
    p_list = subparsers.add_parser("list", help="List ingested papers")
    p_list.set_defaults(func=cmd_list)

    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
