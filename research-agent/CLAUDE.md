# CLAUDE.md — Research Agent

AI-driven multi-stage academic research system. Produces graduate-level papers through an 8-phase iterative workflow.

## Architecture

```
User Request → AGENT.md (orchestrator) → phases/ (stage instructions) → prompts/ (role behaviors) → tools/ (support)
```

- **AGENT.md** — Master orchestrator. Loads phase instructions, role prompts, manages the research lifecycle.
- **phases/** — Stage-specific instructions (01–08), each defining goals, steps, quality gates, and outputs.
- **prompts/** — Five role prompts: researcher-system, search-strategist, critical-reader, synthesizer, academic-writer.
- **tools/***.py** — Python utilities for search, state management, and Obsidian vault integration.
- **sources.json** — Data source registry with tiered routing rules (Tier 1 academic APIs → Tier 2 specialized sources → Tier 3 general search).

## Key Files

| File | Purpose |
|------|---------|
| `AGENT.md` | Master workflow — read first |
| `phases/0X-*.md` | Per-phase instructions (8 stages) |
| `prompts/*.md` | Role prompt templates |
| `tools/search.py` | Unified search across all registered sources |
| `tools/manage-state.py` | CRUD for `research/{slug}/state.json` |
| `tools/obsidian.py` | Save search results to Obsidian vault with backlinks |
| `tools/init-research.sh` | Quick-start shell wrapper (delegates to manage-state.py) |
| `sources.json` | Data source registry and routing configuration |

## Common Commands

```bash
# Initialize a new research project
bash tools/init-research.sh "Research Topic" "topic-slug"

# Or via Python directly
python tools/manage-state.py init topic-slug "Research Topic"

# Search academic sources
python tools/search.py search openalex "machine learning" --limit 10
python tools/search.py search semantic-scholar "deep learning" --limit 10 --year-from 2022
python tools/search.py cite openalex W123456789 --direction forward
python tools/search.py lookup crossref 10.1234/example

# Check research status
python tools/manage-state.py status topic-slug

# Advance to next phase
python tools/manage-state.py advance topic-slug

# Update stats
python tools/manage-state.py stats topic-slug search_count=5 sources_collected=12

# Add research log entry
python tools/manage-state.py log topic-slug "Completed initial literature search"
```

## Data Sources (sources.json)

**Tier 1** — Structured academic APIs: Semantic Scholar, OpenAlex, arXiv, CrossRef, PubMed
**Tier 2** — Specialized sources: CNKI (Chinese), Wanfang (Chinese/technical), Google Books
**Tier 3** — General purpose: dokobot (browser-driven), WebSearch/WebFetch (built-in)

Routing is configured by purpose (e.g., "find-foundational-papers" → semantic-scholar, openalex) and by source type (e.g., "book" → openalex, google-books). See `sources.json` for the full routing table.

## Research Directory Layout

```
research/{slug}/
├── state.json       # Phase tracking, timestamps, stats
├── plan.md          # Research plan (populated during Phase 1)
├── research-log.md  # Session log
├── sources/         # Collected bibliography
├── notes/           # Deep reading notes
├── drafts/          # Chapter drafts (Phase 6)
└── output/          # Final output (Phase 8)
```

## Quality Standards

Each phase has defined quality gates (see README.md for the full table). Phase advancement requires user sign-off. The system supports backtracking — if a later phase reveals gaps, you can return to an earlier stage.
