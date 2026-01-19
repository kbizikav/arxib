## Purpose

Given an arXiv paper link as input, enable an AI agent to handle the entire pipeline of paper ingestion, related literature (important prior works) tracking, and natural language question answering/research idea generation.
By leveraging large-context LLMs (e.g., Gemini Flash), the following goals are achieved:

- Improved accuracy in selecting important prior works
- Automatic correction of layout issues in saved HTML (improved readability)

---

## Technologies Used

- Implementation language: **Python**
- Operations:
  - Use **Gemini Flash or other large-context LLMs** for selecting important prior works and HTML layout correction
  - **For question answering (5) and research idea proposals (6), use Claude Code with high thinking effort (deep reasoning and consideration)**

---

## Input

- arXiv paper URL (e.g., `https://arxiv.org/abs/XXXX.XXXXX`)
- Natural language questions (questions about paper content, comparisons, research idea requests, etc.)
- (Optional) Citation tracking settings: number of important citations, recursion depth, etc.
- (Optional) HTML correction quality settings: minor/major corrections, correction tolerance, etc.

---

## Output

- Saved paper content data (HTML as the authoritative source, with "corrected HTML" saved as needed)
- Paper metadata (title, authors, arXiv ID, acquisition timestamp, source URL, etc.) saved in machine-readable format
- References (citation list) saved in machine-readable format
- For papers ingested as important citations, links to local storage (cross-references) are added
- Answers to questions (based on paper context) and research idea proposals

---

## Functional Requirements

### 1. Paper Ingestion (Ingest)

- Retrieve papers from arXiv URL and save locally.
- Save HTML as the authoritative source (prioritizing original reference accessibility and post-processing flexibility).
- Extract and save body text for search and QA purposes.

### 2. Saved HTML Layout Correction (LLM-assisted HTML Cleanup)

- Use large-context LLMs (e.g., Gemini Flash) to improve readability of retrieved HTML.
- Correction targets include "display issues, unnecessary elements, paragraph/heading structure problems, formula/table display issues" and other layout quality concerns.
- Corrected HTML must satisfy the following conditions:
  - No content alteration (rewording, summarization, or additional explanations are prohibited)
  - Limited to structure and decoration corrections (tag corrections, heading hierarchy, line breaks, removal of unnecessary elements, CSS application, etc.)
  - Preserve source URL and identification information

### 3. Reference Extraction (References)

- Extract references from the paper and save in machine-readable format.
- For each reference, identify and record arXiv ID/DOI/URL/title as much as possible.
- Continue processing even if extraction is incomplete (save whatever can be extracted).

### 4. Important Prior Work Selection (LLM-based Important Citation Selection)

- Use Gemini Flash or other LLMs to select "seemingly important prior works" from references.
- Input to LLM should include at least:
  - Paper overview (title/abstract/Intro/Related Work and other key sections)
  - Reference list (with in-text citation context if possible)

- LLM output should include at least:
  - List of important citation candidates (top N items)
  - Importance reason for each candidate (e.g., methodological foundation, evaluation metric source, assumptions, definitions, representative prior works, etc.)
  - If possible, correspondence to "which claims in this paper are related"

- Based on selection results, ingest (1) the selected citation papers.
- Enable cross-referencing between ingested papers via links to local storage.

### 5. Natural Language Question Answering (QA)

- Answer user's natural language questions based on the context of ingested papers (single or multiple).
- Answers should show evidence in a traceable format (at minimum, provide referenced paper ID and relevant section/excerpt).
- **This function uses Claude Code with high thinking effort (deep reasoning and consideration).**

### 6. Research Idea Proposal (Ideation)

- Propose research ideas based on paper assumptions, constraints, and open problems.
- Ideas should be concrete (hypothesis, differences, novelty, verification plan, risks, etc.).
- **This function uses Claude Code with high thinking effort (deep reasoning and consideration).**

---

## Non-Functional Requirements (Quality & Robustness)

- Minimum viable configuration: HTML storage + LLM assistance (HTML correction/important citation selection) + text extraction + QA should work at minimum.
- Robustness:
  - If HTML correction LLM fails, continue with "original HTML only" storage.
  - If important citation selection LLM fails, continue with "rule-based (citation count, etc.) provisional selection."

- Reproducibility: Same arXiv ID should be processed with the same storage location and management system.
