#!/usr/bin/env python3
"""
quality-gate.py - structured research quality checks

Usage:
  python tools/quality-gate.py init <slug> [--force]
  python tools/quality-gate.py check <slug> <phase>
  python tools/quality-gate.py status <slug>

The gate files model the argument chain:
Question -> Claim -> Evidence -> Source -> Note -> Section
"""

import json
import os
import re
import sys
from datetime import datetime, timezone

RESEARCH_DIR = "research"
MODEL_FILES = {
    "questions": "questions.json",
    "claims": "claims.json",
    "evidence": "evidence.json",
    "counterpoints": "counterpoints.json",
    "source_scores": "source-scores.json",
    "quality_report": "quality-report.json",
}

if hasattr(sys.stdout, "reconfigure"):
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
if hasattr(sys.stderr, "reconfigure"):
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")


def now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def research_path(slug, *parts):
    return os.path.join(RESEARCH_DIR, slug, *parts)


def load_json(path, default):
    if not os.path.exists(path):
        return default
    with open(path, "r", encoding="utf-8") as f:
        return json.load(f)


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
        f.write("\n")


def model_template(name):
    common = {
        "version": "1.0",
        "kind": name,
        "updated_at": now_iso(),
    }
    if name == "questions":
        common["items"] = []
        common["schema"] = {
            "id": "q1",
            "text": "research question",
            "type": "main|sub",
            "status": "open|answered|revised",
            "claim_ids": [],
        }
    elif name == "claims":
        common["items"] = []
        common["schema"] = {
            "id": "c1",
            "text": "falsifiable claim",
            "question_ids": [],
            "evidence_ids": [],
            "counterpoint_ids": [],
            "section_ids": [],
            "status": "draft|supported|contested|retired",
        }
    elif name == "evidence":
        common["items"] = []
        common["schema"] = {
            "id": "e1",
            "source_id": "openalex:W...",
            "note_id": "notes/S01.md",
            "claim_ids": [],
            "quote": "",
            "paraphrase": "",
            "strength": "weak|medium|strong",
            "limitations": "",
        }
    elif name == "counterpoints":
        common["items"] = []
        common["schema"] = {
            "id": "cp1",
            "claim_id": "c1",
            "text": "serious objection",
            "evidence_ids": [],
            "response": "",
        }
    elif name == "source_scores":
        common["items"] = []
        common["schema"] = {
            "source_id": "openalex:W...",
            "relevance": 0,
            "credibility": 0,
            "recency": 0,
            "methodological_value": 0,
            "notes": "",
        }
    elif name == "quality_report":
        common["checks"] = []
    return common


def cmd_init(slug, force=False):
    base = research_path(slug)
    if not os.path.isdir(base):
        print_json({"ok": False, "error": f"研究项目不存在: {slug}"})
        sys.exit(1)

    created = []
    skipped = []
    for name, filename in MODEL_FILES.items():
        path = research_path(slug, filename)
        if os.path.exists(path) and not force:
            skipped.append(filename)
            continue
        write_json(path, model_template(name))
        created.append(filename)

    print_json({"ok": True, "slug": slug, "created": created, "skipped": skipped})


def source_files(slug):
    sources_dir = research_path(slug, "sources")
    if not os.path.isdir(sources_dir):
        return []
    return [
        os.path.join(sources_dir, name)
        for name in os.listdir(sources_dir)
        if name.endswith(".md")
    ]


def note_files(slug):
    notes_dir = research_path(slug, "notes")
    if not os.path.isdir(notes_dir):
        return []
    return [
        os.path.join(notes_dir, name)
        for name in os.listdir(notes_dir)
        if name.endswith(".md")
    ]


def draft_files(slug):
    drafts_dir = research_path(slug, "drafts")
    if not os.path.isdir(drafts_dir):
        return []
    return [
        os.path.join(drafts_dir, name)
        for name in os.listdir(drafts_dir)
        if name.endswith(".md") and not name.startswith("revision")
    ]


def load_items(slug, name):
    data = load_json(research_path(slug, MODEL_FILES[name]), {"items": []})
    return data.get("items", [])


def add(checks, ok, code, message, detail=None):
    checks.append({
        "ok": ok,
        "code": code,
        "message": message,
        "detail": detail,
    })


def check_phase_1(slug, checks):
    plan_path = research_path(slug, "plan.md")
    if not os.path.exists(plan_path):
        add(checks, False, "missing_plan", "Phase 1 requires plan.md")
        return
    text = read_text(plan_path)
    add(checks, "## 研究问题" in text or "research question" in text.lower(), "research_question", "plan.md states a research question")
    questions = load_items(slug, "questions")
    add(checks, len(questions) >= 1, "structured_questions", "questions.json contains at least one question")


def check_phase_2(slug, checks):
    sources = source_files(slug)
    add(checks, len(sources) >= 15, "source_count", "at least 15 source notes collected", {"count": len(sources)})
    scores = load_items(slug, "source_scores")
    scored_ids = {item.get("source_id") for item in scores}
    add(checks, len(scored_ids) >= min(15, len(sources)), "source_scores", "collected sources have quality scores", {"scored": len(scored_ids)})


def check_phase_3(slug, checks):
    notes = note_files(slug)
    add(checks, len(notes) >= 5, "reading_notes", "at least 5 reading notes exist", {"count": len(notes)})
    weak = []
    for path in notes:
        text = read_text(path)
        quote_count = text.count("> ")
        has_limits = any(token in text for token in ("局限", "怀疑", "limitation", "weakness"))
        if quote_count < 3 or not has_limits:
            weak.append(os.path.basename(path))
    add(checks, not weak, "note_depth", "each note has >=3 quotes and a limitation/critique", {"weak_notes": weak})
    evidence = load_items(slug, "evidence")
    add(checks, len(evidence) >= len(notes), "structured_evidence", "evidence.json captures note-level evidence", {"evidence": len(evidence)})


def check_phase_4(slug, checks):
    synthesis = research_path(slug, "synthesis.md")
    add(checks, os.path.exists(synthesis), "synthesis_exists", "synthesis.md exists")
    claims = load_items(slug, "claims")
    evidence = {item.get("id"): item for item in load_items(slug, "evidence")}
    counterpoints = load_items(slug, "counterpoints")
    supported = [
        claim for claim in claims
        if len([eid for eid in claim.get("evidence_ids", []) if eid in evidence]) >= 2
    ]
    add(checks, len(claims) >= 2, "claim_count", "at least 2 structured claims exist", {"count": len(claims)})
    add(checks, len(supported) == len(claims) and bool(claims), "claim_evidence", "each claim has at least 2 evidence links")
    add(checks, len(counterpoints) >= 1, "counterpoints", "at least 1 serious counterpoint is recorded")


def check_phase_5(slug, checks):
    outline = research_path(slug, "outline.md")
    add(checks, os.path.exists(outline), "outline_exists", "outline.md exists")
    text = read_text(outline) if os.path.exists(outline) else ""
    section_count = len(re.findall(r"^##+\s+", text, flags=re.MULTILINE))
    claims = load_items(slug, "claims")
    mapped = [claim for claim in claims if claim.get("section_ids")]
    add(checks, section_count >= 4, "outline_sections", "outline has at least 4 sections", {"sections": section_count})
    add(checks, len(mapped) == len(claims) and bool(claims), "claim_section_map", "each claim maps to one or more outline sections")


def check_phase_6(slug, checks):
    drafts = draft_files(slug)
    add(checks, len(drafts) >= 3, "draft_count", "at least 3 chapter drafts exist", {"count": len(drafts)})
    claims = load_items(slug, "claims")
    used_claims = set()
    for path in drafts:
        text = read_text(path)
        for claim in claims:
            cid = claim.get("id")
            if cid and cid in text:
                used_claims.add(cid)
    add(checks, len(used_claims) == len(claims) and bool(claims), "draft_claim_trace", "drafts reference all structured claim ids")


def check_phase_7(slug, checks):
    base = research_path(slug)
    report = research_path(slug, "drafts", "revision-report.md")
    round_files = [
        name for name in os.listdir(base)
        if re.match(r"revision-round-[1-5]\.md$", name)
    ] if os.path.isdir(base) else []
    has_report = os.path.exists(report)
    add(checks, has_report or len(round_files) >= 5, "revision_report", "revision report or five round summaries exist", {
        "legacy_report": has_report,
        "round_files": len(round_files),
    })
    if has_report:
        text = read_text(report)
        rounds = len(re.findall(r"Round\s+[1-5]|第[一二三四五]轮", text, flags=re.IGNORECASE))
    else:
        rounds = len(round_files)
    add(checks, rounds >= 5, "revision_rounds", "revision output covers 5 rounds", {"rounds": rounds})
    audit = research_path(slug, "audit-drafts.md")
    add(checks, os.path.exists(audit), "draft_audit", "audit-drafts.md exists")


def check_phase_8(slug, checks):
    final = research_path(slug, "output", "final-paper.md")
    add(checks, os.path.exists(final), "final_paper", "final-paper.md exists")
    text = read_text(final) if os.path.exists(final) else ""
    has_refs = "参考文献" in text or "References" in text
    has_abstract = "摘要" in text or "Abstract" in text
    add(checks, has_abstract, "abstract", "final paper contains an abstract")
    add(checks, has_refs, "references", "final paper contains references")
    diagram_issues = mermaid_diagram_issues(text)
    add(checks, not diagram_issues, "mermaid_diagrams", "optional Mermaid diagrams have captions and text references", {
        "issues": diagram_issues,
    })
    audit = research_path(slug, "audit-final.md")
    add(checks, os.path.exists(audit), "final_audit", "audit-final.md exists")


def mermaid_diagram_issues(text):
    blocks = list(re.finditer(r"```mermaid\s*\n.*?\n```", text, flags=re.DOTALL | re.IGNORECASE))
    if not blocks:
        return []

    text_without_blocks = re.sub(r"```mermaid\s*\n.*?\n```", "", text, flags=re.DOTALL | re.IGNORECASE)
    issues = []
    for idx, block in enumerate(blocks, start=1):
        tail = text[block.end(): block.end() + 600]
        caption = re.search(r"(图|Figure)\s*(\d+)[\.:：]", tail, flags=re.IGNORECASE)
        if not caption:
            issues.append({"diagram": idx, "problem": "missing caption after Mermaid block"})
            continue

        label_pattern = rf"{re.escape(caption.group(1))}\s*{re.escape(caption.group(2))}\b"
        references = re.findall(label_pattern, text_without_blocks, flags=re.IGNORECASE)
        if len(references) < 2:
            issues.append({"diagram": idx, "problem": "caption exists but diagram is not referenced in surrounding prose"})
    return issues


PHASE_CHECKS = {
    "1": check_phase_1,
    "2": check_phase_2,
    "3": check_phase_3,
    "4": check_phase_4,
    "5": check_phase_5,
    "6": check_phase_6,
    "7": check_phase_7,
    "8": check_phase_8,
}


def cmd_check(slug, phase):
    if phase.lower().startswith("phase"):
        phase = phase.lower().replace("phase", "").strip()
    if phase not in PHASE_CHECKS:
        print_json({"ok": False, "error": f"未知阶段: {phase}", "available": sorted(PHASE_CHECKS.keys())})
        sys.exit(1)
    if not os.path.isdir(research_path(slug)):
        print_json({"ok": False, "error": f"研究项目不存在: {slug}"})
        sys.exit(1)

    checks = []
    missing = [
        filename for filename in MODEL_FILES.values()
        if not os.path.exists(research_path(slug, filename))
    ]
    add(checks, not missing, "model_files", "structured quality model files exist", {"missing": missing})
    PHASE_CHECKS[phase](slug, checks)

    ok = all(item["ok"] for item in checks)
    report = {
        "ok": ok,
        "slug": slug,
        "phase": int(phase),
        "checked_at": now_iso(),
        "checks": checks,
    }
    append_quality_report(slug, report)
    print_json(report)
    if not ok:
        sys.exit(1)


def cmd_status(slug):
    if not os.path.isdir(research_path(slug)):
        print_json({"ok": False, "error": f"研究项目不存在: {slug}"})
        sys.exit(1)
    files = {}
    for name, filename in MODEL_FILES.items():
        path = research_path(slug, filename)
        data = load_json(path, {})
        files[filename] = {
            "exists": os.path.exists(path),
            "items": len(data.get("items", [])) if isinstance(data, dict) else 0,
        }
    print_json({"ok": True, "slug": slug, "files": files})


def append_quality_report(slug, report):
    path = research_path(slug, MODEL_FILES["quality_report"])
    data = load_json(path, model_template("quality_report"))
    data["updated_at"] = now_iso()
    checks = data.setdefault("checks", [])
    if isinstance(checks, dict):
        # migrate legacy dict format to list
        legacy = checks
        data["checks"] = [{"phase": "pre-gate", "legacy_checks": legacy}]
        checks = data["checks"]
    checks.append(report)
    write_json(path, data)


def read_text(path):
    with open(path, "r", encoding="utf-8") as f:
        return f.read()


def print_json(data):
    print(json.dumps(data, ensure_ascii=False, indent=2))


def main():
    if len(sys.argv) < 3:
        print(__doc__)
        sys.exit(1)

    command = sys.argv[1]
    slug = sys.argv[2]

    if command == "init":
        cmd_init(slug, force="--force" in sys.argv[3:])
    elif command == "check":
        if len(sys.argv) < 4:
            print("Usage: python tools/quality-gate.py check <slug> <phase>")
            sys.exit(1)
        cmd_check(slug, sys.argv[3])
    elif command == "status":
        cmd_status(slug)
    else:
        print(f"未知命令: {command}")
        print(__doc__)
        sys.exit(1)


if __name__ == "__main__":
    main()
