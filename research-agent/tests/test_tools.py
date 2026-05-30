import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


PROJECT_DIR = Path(__file__).resolve().parents[1]
SEARCH_PATH = PROJECT_DIR / "tools" / "search.py"
MANAGE_STATE_PATH = PROJECT_DIR / "tools" / "manage-state.py"
OBSIDIAN_PATH = PROJECT_DIR / "tools" / "obsidian.py"
QUALITY_GATE_PATH = PROJECT_DIR / "tools" / "quality-gate.py"


def load_module(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class SearchToolTests(unittest.TestCase):
    def setUp(self):
        self.search = load_module("search_tool", SEARCH_PATH)

    def test_openalex_backward_citations_return_entries(self):
        responses = {
            "https://api.openalex.org/works/W1?select=referenced_works": {
                "referenced_works": ["https://api.openalex.org/works/W2"]
            },
            "https://api.openalex.org/works/W2": {
                "id": "https://openalex.org/W2",
                "title": "Reference Work",
                "authorships": [],
                "publication_year": 2020,
                "cited_by_count": 4,
                "primary_location": None,
            },
        }

        def fake_http_get(url, **kwargs):
            return json.dumps(responses[url])

        self.search.http_get = fake_http_get
        config = {"api": {"base": "https://api.openalex.org"}, "tool_config": {"rate_limit_delay_ms": 0}}

        results = self.search.cite_openalex(config, "W1", "backward")

        self.assertEqual(1, len(results))
        self.assertEqual("openalex:W2", results[0]["id"])
        self.assertEqual("Reference Work", results[0]["title"])

    def test_openalex_inverted_abstract_is_reconstructed(self):
        work = {
            "id": "https://openalex.org/W1",
            "title": "Work",
            "authorships": [],
            "publication_year": 2024,
            "cited_by_count": 2,
            "primary_location": None,
            "inverted_abstract_index": {"hello": [0], "research": [2], "world": [1]},
        }

        entry = self.search.openalex_work_to_entry(work)

        self.assertEqual("hello world research", entry["abstract"])

    def test_registered_but_unsupported_source_returns_json_error(self):
        proc = subprocess.run(
            [sys.executable, str(SEARCH_PATH), "search", "dokobot", "test", "--limit", "1"],
            cwd=PROJECT_DIR,
            capture_output=True,
            text=True,
            encoding="utf-8",
        )

        self.assertNotEqual(0, proc.returncode)
        payload = json.loads(proc.stdout)
        self.assertIn("不支持数据源", payload["error"])

    def test_anysearch_markdown_results_are_normalized(self):
        markdown = """## Search Results (2 results, 1000ms)

### 1. pengcuo/FlashMLA-ETAP - GitHub
- **URL**: https://github.com/pengcuo/FlashMLA-ETAP
- Repository: pengcuo/FlashMLA-ETAP - Stars: 17 - Created: 2025-05-11T14:27:20Z

### 2. FlashMLA-ETAP: Efficient Transpose Attention Pipeline
- **URL**: https://arxiv.org/abs/2506.01969
- This paper introduces FlashMLA-ETAP, a novel framework.
"""

        results = self.search.parse_anysearch_results(markdown, query="FlashMLA")

        self.assertEqual(2, len(results))
        self.assertEqual("anysearch", results[0]["source"])
        self.assertEqual("code", results[0]["source_type"])
        self.assertEqual(2025, results[0]["year"])
        self.assertEqual("preprint", results[1]["source_type"])
        self.assertEqual("arxiv.org", results[1]["venue"])
        self.assertEqual(2025, results[1]["year"])


class ManageStateTests(unittest.TestCase):
    def test_init_refuses_existing_project_without_force(self):
        with tempfile.TemporaryDirectory() as tmp:
            first = subprocess.run(
                [sys.executable, str(MANAGE_STATE_PATH), "init", "demo", "Demo Topic"],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            second = subprocess.run(
                [sys.executable, str(MANAGE_STATE_PATH), "init", "demo", "Demo Topic"],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            forced = subprocess.run(
                [sys.executable, str(MANAGE_STATE_PATH), "init", "demo", "Demo Topic", "--force"],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            self.assertEqual(0, first.returncode)
            self.assertNotEqual(0, second.returncode)
            self.assertEqual(0, forced.returncode)
            self.assertTrue((Path(tmp) / "research" / "demo" / "state.json").exists())


class ObsidianToolTests(unittest.TestCase):
    def test_save_and_link_sources(self):
        data = [
            {
                "id": "test:1",
                "title": "First Paper",
                "authors": [{"name": "Ada Lovelace"}],
                "year": 2024,
                "abstract": "A first abstract.",
                "citation_count": 10,
                "source_type": "journal-article",
                "venue": "Journal of Tests",
                "external_ids": {"doi": "10.0000/first"},
                "source": "fixture",
                "url": "https://example.test/first",
            },
            {
                "id": "test:2",
                "title": "Second Paper",
                "authors": [{"name": "Grace Hopper"}],
                "year": 2023,
                "abstract": "A second abstract.",
                "citation_count": 5,
                "source_type": "conference-paper",
                "venue": "TestConf",
                "external_ids": {},
                "source": "fixture",
                "url": "https://example.test/second",
            },
        ]

        with tempfile.TemporaryDirectory() as tmp:
            save = subprocess.run(
                [sys.executable, str(OBSIDIAN_PATH), "save", tmp, "demo"],
                input=json.dumps(data),
                capture_output=True,
                text=True,
                encoding="utf-8",
            )
            link = subprocess.run(
                [sys.executable, str(OBSIDIAN_PATH), "link", tmp, "demo", "test:1", "test:2"],
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            first = Path(tmp) / "demo" / "sources" / "First Paper.md"
            second = Path(tmp) / "demo" / "sources" / "Second Paper.md"

            self.assertEqual(0, save.returncode, save.stderr)
            self.assertEqual(0, link.returncode, link.stdout + link.stderr)
            self.assertTrue(first.exists())
            self.assertTrue(second.exists())
            self.assertIn("[[Second Paper|Second Paper]]", first.read_text(encoding="utf-8"))
            self.assertIn("[[First Paper|First Paper]]", second.read_text(encoding="utf-8"))


class QualityGateTests(unittest.TestCase):
    def test_init_creates_structured_model_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "research" / "demo"
            project.mkdir(parents=True)

            proc = subprocess.run(
                [sys.executable, str(QUALITY_GATE_PATH), "init", "demo"],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            self.assertEqual(0, proc.returncode, proc.stdout + proc.stderr)
            self.assertTrue((project / "questions.json").exists())
            self.assertTrue((project / "claims.json").exists())
            self.assertTrue((project / "evidence.json").exists())
            self.assertTrue((project / "counterpoints.json").exists())

    def test_phase_4_gate_requires_traceable_claims(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "research" / "demo"
            project.mkdir(parents=True)
            (project / "synthesis.md").write_text("# Synthesis\n", encoding="utf-8")

            subprocess.run(
                [sys.executable, str(QUALITY_GATE_PATH), "init", "demo"],
                cwd=tmp,
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            (project / "claims.json").write_text(json.dumps({
                "version": "1.0",
                "kind": "claims",
                "items": [
                    {"id": "c1", "text": "Claim 1", "evidence_ids": ["e1", "e2"], "counterpoint_ids": ["cp1"]},
                    {"id": "c2", "text": "Claim 2", "evidence_ids": ["e2", "e3"], "counterpoint_ids": []},
                ],
            }), encoding="utf-8")
            (project / "evidence.json").write_text(json.dumps({
                "version": "1.0",
                "kind": "evidence",
                "items": [
                    {"id": "e1", "source_id": "s1"},
                    {"id": "e2", "source_id": "s2"},
                    {"id": "e3", "source_id": "s3"},
                ],
            }), encoding="utf-8")
            (project / "counterpoints.json").write_text(json.dumps({
                "version": "1.0",
                "kind": "counterpoints",
                "items": [{"id": "cp1", "claim_id": "c1", "text": "Objection"}],
            }), encoding="utf-8")

            proc = subprocess.run(
                [sys.executable, str(QUALITY_GATE_PATH), "check", "demo", "4"],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            self.assertEqual(0, proc.returncode, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertTrue(report["ok"])

    def test_phase_8_accepts_referenced_mermaid_diagram(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "research" / "demo"
            output = project / "output"
            output.mkdir(parents=True)
            (project / "audit-final.md").write_text("# Audit\n\n## Verdict\npass\n", encoding="utf-8")
            final_text = """# Demo

## 摘要
本文说明研究流程。

如图 1 所示，该流程由问题、证据和论点组成。

```mermaid
flowchart TD
  A[Question] --> B[Evidence]
  B --> C[Claim]
```
图 1. Research argument flow.

## 参考文献
- Example.
"""
            (output / "final-paper.md").write_text(final_text, encoding="utf-8")

            subprocess.run(
                [sys.executable, str(QUALITY_GATE_PATH), "init", "demo"],
                cwd=tmp,
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            proc = subprocess.run(
                [sys.executable, str(QUALITY_GATE_PATH), "check", "demo", "8"],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            self.assertEqual(0, proc.returncode, proc.stdout + proc.stderr)
            report = json.loads(proc.stdout)
            self.assertTrue(report["ok"])

    def test_phase_8_rejects_unexplained_mermaid_diagram(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp) / "research" / "demo"
            output = project / "output"
            output.mkdir(parents=True)
            (project / "audit-final.md").write_text("# Audit\n\n## Verdict\npass\n", encoding="utf-8")
            final_text = """# Demo

## 摘要
本文说明研究流程。

```mermaid
flowchart TD
  A --> B
```

## 参考文献
- Example.
"""
            (output / "final-paper.md").write_text(final_text, encoding="utf-8")

            subprocess.run(
                [sys.executable, str(QUALITY_GATE_PATH), "init", "demo"],
                cwd=tmp,
                check=True,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            proc = subprocess.run(
                [sys.executable, str(QUALITY_GATE_PATH), "check", "demo", "8"],
                cwd=tmp,
                capture_output=True,
                text=True,
                encoding="utf-8",
            )

            self.assertNotEqual(0, proc.returncode)
            report = json.loads(proc.stdout)
            self.assertFalse(report["ok"])
            self.assertIn("mermaid_diagrams", {item["code"] for item in report["checks"] if not item["ok"]})


if __name__ == "__main__":
    unittest.main()
