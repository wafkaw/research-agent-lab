# Research Quality Model

This project treats research quality as a traceable argument graph, not only as a writing style target.

## Core Chain

```text
Question -> Claim -> Evidence -> Source -> Note -> Section
```

The chain is stored in structured files under `research/<slug>/`:

- `questions.json`: main and sub research questions.
- `claims.json`: falsifiable claims that answer one or more questions.
- `evidence.json`: quotes, paraphrases, and observations tied to sources and notes.
- `counterpoints.json`: serious objections and limitations tied to claims.
- `source-scores.json`: relevance, credibility, recency, and methodological value scores.
- `quality-report.json`: machine-readable results from quality gate checks.

## Commands

Initialize model files after creating a research project:

```bash
python tools/quality-gate.py init <slug>
```

Run a phase gate before advancing:

```bash
python tools/quality-gate.py check <slug> <phase>
```

Inspect model file status:

```bash
python tools/quality-gate.py status <slug>
```

## Gate Philosophy

The gate is a floor, not a substitute for judgment. Passing a gate means the research has minimum traceability: enough sources, notes, claims, evidence, counterpoints, and section mappings to audit the final report.

The orchestrator should not advance a phase when the gate fails unless it records the reason in `research-log.md` and marks the affected output as incomplete.

## Optional Visual Explanations

Final papers may include Mermaid diagrams when they clarify a process, feedback loop, module interaction, or input-processing-output relationship. Diagrams are optional; absence of diagrams is not a quality failure.

When a Mermaid diagram is present, the Phase 8 gate requires a numbered caption (`图 N.` or `Figure N.`) and at least one prose reference to that label. This keeps diagrams tied to the argument instead of becoming decorative inserts.
