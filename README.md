# arxib

> arXiv + library = **arxib**

A smart library for arXiv papers. Ingest papers, automatically select important prior works, and explore research with AI-powered QA and ideation.

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Set environment variables
cp .env.example .env
# Edit .env to set GEMINI_API_KEY

# Ingest a paper (automatically ingests important prior works)
python main.py ingest 2401.12345
```

## Usage

```bash
python main.py ingest <arxiv_id>
```

This single command automatically performs:

1. Ingest the paper (metadata & Markdown)
2. Select important papers from references using Gemini + Google Search, and find their arXiv IDs
3. Batch ingest the selected papers

**Supported input formats:**
- `2401.12345` - arXiv ID
- `2401.12345v1` - ID with version
- `https://arxiv.org/abs/2401.12345` - URL
- `arXiv:2401.12345` - with prefix
- `hep-th/9901001` - old format

**Options:**
- `--top-n N` - Number of important citations to select (default: 5)
- `-f, --force` - Overwrite existing data

## Other Commands

```bash
# List all ingested papers
python main.py list
```

## Data Structure

```
data/papers/
├── 2401.12345/
│   ├── metadata.json   # Metadata + reference source info (cited_by)
│   ├── content.md      # Paper content (Markdown)
│   └── refs.json       # Important citations
└── ...
```

### metadata.json

```json
{
  "arxiv_id": "1409.0473v7",
  "title": "Neural Machine Translation by Jointly Learning to Align and Translate",
  "authors": ["..."],
  "abstract": "...",
  "cited_by": {
    "arxiv_id": "1706.03762",
    "reason": "The paper that first introduced the attention mechanism..."
  }
}
```

## Question Answering & Research Idea Generation (Claude Code Integration)

When you launch Claude Code in this repository, it can autonomously search papers, perform QA, and generate research ideas based on the instructions in `CLAUDE.md`.

```bash
# Launch Claude Code in the repository
cd arxib
claude

# Example questions
> Explain the computational complexity of self-attention in the Transformer paper
> Compare the ingested papers and summarize the evolution of attention mechanisms
> Propose new research ideas in this field
```

Claude Code can autonomously:
- Search and reference papers in `data/papers/`
- Automatically fetch non-ingested papers using `python main.py ingest`
- Explore related research by following citation relationships (`cited_by`, `important_citations`)

## Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `GEMINI_API_KEY` | Yes | Obtain from [Google AI Studio](https://aistudio.google.com/apikey) |

## Troubleshooting

**HTML fetch fails** - Some papers don't have an HTML version available. Only metadata will be saved.

**arXiv ID not found** - Old papers or papers not registered on arXiv will be skipped.
