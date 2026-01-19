# arxib: Claude Code Instructions

arxib (arXiv + library) is an arXiv paper management system. You can ingest papers, search through them, answer questions, and propose research ideas.

## Data Structure

```
data/papers/
├── {arxiv_id}/
│   ├── metadata.json   # Paper metadata (title, authors, abstract, etc.)
│   ├── content.md      # Full paper content in Markdown
│   └── refs.json       # References and important citations
└── ...
```

### metadata.json
```json
{
  "arxiv_id": "1706.03762v7",
  "title": "Attention Is All You Need",
  "authors": ["Ashish Vaswani", "..."],
  "abstract": "...",
  "published": "2017-06-12T...",
  "categories": ["cs.CL", "cs.LG"],
  "arxiv_url": "https://arxiv.org/abs/1706.03762v7",
  "cited_by": {                    // Present if ingested as important citation
    "arxiv_id": "2401.12345",
    "reason": "..."
  }
}
```

### refs.json
```json
{
  "arxiv_id": "1706.03762",
  "references": [],
  "important_citations": [
    {
      "title": "Neural Machine Translation by Jointly Learning...",
      "arxiv_id": "1409.0473",
      "reason": "Foundation of attention mechanism..."
    }
  ]
}
```

## Available Commands

```bash
# Ingest a paper (also selects and ingests important prior works)
python main.py ingest <arxiv_id_or_url>
python main.py ingest 1706.03762
python main.py ingest https://arxiv.org/abs/1706.03762
python main.py ingest 1706.03762 --top-n 3    # Select 3 important citations
python main.py ingest 1706.03762 -f           # Force re-fetch

# List all ingested papers
python main.py list
```

## How to Search Papers

To find relevant papers in the repository:

1. **List all papers**: Run `python main.py list` or read `data/papers/*/metadata.json`
2. **Search by content**: Use grep/ripgrep on `data/papers/*/content.md`
3. **Find citation relationships**: Check `refs.json` for `important_citations` and `metadata.json` for `cited_by`

## QA (Question Answering)

When the user asks questions about papers:

1. **Identify relevant papers**: Search through `content.md` files for relevant content
2. **Read the full context**: Load `content.md` and `metadata.json` for relevant papers
3. **Provide grounded answers**: Always cite specific papers and sections
4. **Trace citation chains**: Use `cited_by` and `important_citations` to find related works

### QA Response Format

When answering questions:
- Reference specific papers by arXiv ID
- Quote relevant sections from `content.md`
- Explain the relationship between multiple papers if applicable
- If information is missing, suggest ingesting additional papers

Example:
```
Based on the Transformer paper (1706.03762), the self-attention mechanism...

> "Attention is a function that maps a query and a set of key-value pairs to an output"
> (content.md, Section 3.2)

This builds on the attention mechanism introduced by Bahdanau et al. (1409.0473)...
```

## Ideation (Research Idea Proposal)

When proposing research ideas:

1. **Understand the landscape**: Read multiple related papers to identify:
   - Current methods and their limitations
   - Open problems mentioned in conclusions
   - Assumptions that could be challenged

2. **Generate concrete ideas** with:
   - **Hypothesis**: Clear, testable claim
   - **Novelty**: What's different from existing work
   - **Method**: How to implement/test
   - **Expected outcome**: What success looks like
   - **Risks**: Potential issues and mitigations

3. **Ground ideas in literature**: Reference specific papers that:
   - Motivate the problem
   - Provide baseline methods
   - Suggest evaluation approaches

### Ideation Response Format

```
## Research Idea: [Title]

### Motivation
[Problem identified from papers X, Y, Z]

### Hypothesis
[Clear, testable claim]

### Proposed Method
[Concrete approach]

### Novelty
- Compared to [paper X]: ...
- Compared to [paper Y]: ...

### Evaluation Plan
[How to measure success]

### Risks & Mitigations
- Risk 1: ... → Mitigation: ...

### Related Papers
- 1706.03762: Transformer (baseline architecture)
- 1409.0473: Attention mechanism (key technique)
```

## Autonomous Paper Ingestion

When you need more context for QA or Ideation:

1. Check if the paper is already ingested: `python main.py list`
2. If not, ingest it: `python main.py ingest <arxiv_id>`
3. Follow citation chains via `important_citations` in `refs.json`

You can proactively suggest ingesting papers when:
- A user asks about a paper not in the repository
- You find important citations that aren't ingested yet
- A research question requires broader context
