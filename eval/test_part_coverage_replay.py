"""Verify the public fixture and account-scoped library resolution."""

import json
import unittest
from subprocess import CompletedProcess
from unittest.mock import patch

from replay_part_coverage import FIXTURE, catalog_ids, coverage, embedding_receipts, resolve_case


class PartCoverageReplayTest(unittest.TestCase):
    def test_names_resolve_to_account_ids_and_order_is_kept(self):
        case = {"id": "sample", "primary_knowledge_base": "Atlas", "knowledge_bases": ["Cedar", "Atlas"]}
        catalog = [{"name": "Atlas", "id": 23}, {"name": "Cedar", "id": 7}, {"name": "Other", "id": 5}]
        ids = catalog_ids(catalog, case["knowledge_bases"])
        self.assertEqual(resolve_case(case, ids), {
            "primary_knowledge_base": {"name": "Atlas", "id": 23},
            "knowledge_bases": [{"name": "Cedar", "id": 7}, {"name": "Atlas", "id": 23}],
        })

    def test_missing_and_duplicate_library_names_fail(self):
        atlas = {"name": "Atlas", "id": 9}
        with self.assertRaisesRegex(ValueError, "missing knowledge base: Cedar"):
            catalog_ids([atlas], ["Atlas", "Cedar"])
        with self.assertRaisesRegex(ValueError, "duplicate knowledge base name: Atlas"):
            catalog_ids([atlas, {"name": "Atlas", "id": 12}], ["Atlas"])

    def test_coverage_requires_the_expected_quote_and_source(self):
        parts = [{"label": "switch", "evidence": {"knowledge_base": "Atlas", "filename": "a.md", "quote": "45 seconds"}},
                 {"label": "backup", "evidence": None}]
        sources = [{"knowledge_base_id": 7, "document_filename": "a.md", "content": "45 seconds", "citation_id": 1},
                   {"knowledge_base_id": 9, "document_filename": "a.md", "content": "60 seconds", "citation_id": 2},
                   {"knowledge_base_id": 9, "document_filename": "a.md", "content": "45 seconds", "citation_id": 3}]
        result = coverage(parts, sources, {"Atlas": 9})
        self.assertEqual([row["citation_ids"] for row in result], [[3], []])
        self.assertEqual([row["answerable"] for row in result], [True, False])

    def test_public_cases_have_the_intended_limits_and_verifiable_quotes(self):
        data = json.loads(FIXTURE.read_text(encoding="utf-8"))
        docs = {(kb["name"], doc["filename"]): doc["content"]
                for kb in data["knowledge_bases"] for doc in kb["documents"]}
        cases = {case["id"]: case for case in data["cases"]}
        eight = cases["eight_library_competition"]
        self.assertEqual(len(eight["knowledge_bases"]), 8)
        self.assertEqual(eight["top_k"], 8)
        self.assertFalse(eight["rerank"])
        self.assertGreater(len(cases["long_three_parts"]["query"]), 512)
        self.assertEqual(len(cases["long_three_parts"]["parts"]), 3)
        for case in cases.values():
            for part in case["parts"]:
                proof = part["evidence"]
                if proof:
                    self.assertIn(proof["knowledge_base"], case["knowledge_bases"])
                    self.assertIn(proof["quote"], docs[proof["knowledge_base"], proof["filename"]])

    def test_embedding_receipts_count_inputs_and_only_report_provider_tokens(self):
        snapshot = {"started_at": "2026-01-01T00:00:00+00:00", "latency": {"embedding_provider": {"calls": 2}}}
        rows = [
            {"event": "b'embedding_api_success'", "timestamp": "b'2026-01-01T00:00:00.099Z'",
             "batch_size": 3, "total_tokens": 40, "provider_total_tokens": 40},
            {"event": "b'embedding_api_success'", "timestamp": "b'2026-01-01T00:00:00.200Z'",
             "batch_size": 1, "total_tokens": 10, "provider_total_tokens": None},
        ]
        proc = CompletedProcess([], 0, stdout="\n".join(map(json.dumps, rows)))
        with patch("replay_part_coverage.subprocess.run", return_value=proc):
            self.assertEqual(embedding_receipts("docker", "benchmark", snapshot, 100), {
                "inputs_by_request": [3, 1], "total_inputs": 4, "first_search_inputs": 3,
                "provider_total_tokens": None,
            })
