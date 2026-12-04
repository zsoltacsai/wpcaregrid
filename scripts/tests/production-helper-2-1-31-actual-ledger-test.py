#!/usr/bin/env python3
"""Offline validation of helper 2.1.31 against the real #174 ledger snapshot.

The snapshot is an external, read-only evidence file produced by the release
preparation run. When it is absent this suite skips; it never contacts GitHub
and never mutates a ledger.
"""
from __future__ import annotations

import hashlib
import importlib.util
import json
import os
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SNAPSHOT = Path(os.environ.get(
    "WPCG_REAL_LEDGER_SNAPSHOT",
    "/tmp/opencode/wpcg-validate-2-1-25/ledger-comments.json"))
RECEIPT = Path(os.environ.get(
    "WPCG_VALIDATION_RECEIPT",
    "/tmp/opencode/wpcg-validate-2-1-25/receipt.json"))
PR = 501
HEAD = "c650d140017bbd496d77c2901f91a40207f5dbcb"
BASE = "1a2bb355277fe20da4ea72c9765d6373920e35cd"
MERGE = "ed4159dde1106ba725d90eb6a4887c77ccbf7a2b"
INFRA_COMMENT_ID = 6978459031
PR501_COMMENT_IDS = (7380713707, 7380714354, 7380714864, 7380715456)


def load(name: str, path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


@unittest.skipUnless(SNAPSHOT.is_file(), "real ledger snapshot is not available")
class ActualLedgerTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.items = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
        cls.v31 = load("policy_v31_actual", "scripts/release_review_policy_v3_1.py")
        cls.v32 = load("policy_v32_actual", "scripts/release_review_policy_v3_2.py")
        cls.backend = load("backend_2126_actual",
                           "scripts/deployment_backend_v2_1_31.py")

    def test_snapshot_is_the_1573_comment_issue_174_ledger(self):
        self.assertEqual(len(self.items), 1573)
        self.assertTrue(all(item.get("issue_url", "").endswith("/issues/174")
                            for item in self.items))

    def test_existing_infrastructure_record_is_present_and_unfiltered(self):
        matches = [item for item in self.items if item.get("id") == INFRA_COMMENT_ID]
        self.assertEqual(len(matches), 1)
        item = matches[0]
        self.assertEqual(item["user"]["login"], "zsoltacsai")
        self.assertEqual(item["author_association"], "OWNER")
        self.assertIn("role=infrastructure\n", item["body"])
        self.assertIn("\npr=426\n", item["body"])
        self.assertEqual(
            hashlib.sha256(item["body"].encode()).hexdigest(),
            "45322c267c06feb7d9a81a9bcb390e3d76ae3c0cc78cc0046e578212e6a0cd2d")
        # The snapshot still contains every one of the four PR #501 records.
        present = {item.get("id") for item in self.items}
        self.assertTrue(set(PR501_COMMENT_IDS).issubset(present))

    def test_v31_rejects_and_v32_passes_the_same_snapshot(self):
        with self.assertRaisesRegex(self.v31.ReviewRefused,
                                    "review_record_invalid"):
            self.v31.verify_agent_release_reviews(
                self.items, pr_number=PR, head_sha=HEAD,
                repository_owner="zsoltacsai")
        records = self.v32.verify_agent_release_reviews(
            self.items, pr_number=PR, head_sha=HEAD,
            repository_owner="zsoltacsai")
        self.assertEqual(set(records), {"integration_qa", "appsec"})
        self.assertEqual(records["integration_qa"]["id"], 7380715456)
        self.assertEqual(records["appsec"]["id"], 7380714354)
        self.assertEqual(records["integration_qa"]["agent"], "integrationqa.pr501.c650d140")
        self.assertEqual(records["appsec"]["agent"], "codex.appsec.pr501.c650d140")
        self.assertNotIn("infrastructure", records)

    def test_backend_binds_both_exact_head_report_artifacts(self):
        records = self.backend._verify_agent_release_reviews_v3(
            self.items, pr_number=PR, head_sha=HEAD,
            repository_owner="zsoltacsai")
        self.backend._verify_review_report_artifacts(
            self.items, records=records, pr_number=PR, head_sha=HEAD,
            base_sha=BASE, repository_owner="zsoltacsai")
        self.assertEqual({role: record["id"] for role, record in records.items()},
                         {"integration_qa": 7380715456, "appsec": 7380714354})

    def test_exactly_four_pr501_review_and_artifact_records(self):
        found = []
        for item in self.items:
            body = item.get("body")
            if not isinstance(body, str):
                continue
            if body.startswith("WPCG_RELEASE_REVIEW_V3\n"):
                match = self.v32._RECORD.fullmatch(body)
                if match is not None and int(match.group(2)) == PR:
                    found.append((item["id"], match.group(1)))
            elif body.startswith("WPCG_RELEASE_REVIEW_ARTIFACT_V3\n"):
                fields = self.backend._artifact_body_fields(body)
                if fields is not None and int(fields["pr"]) == PR:
                    found.append((item["id"], fields["role"]))
        self.assertEqual(sorted(found), sorted([
            (7380713707, "appsec"),
            (7380714354, "appsec"),
            (7380714864, "integration_qa"),
            (7380715456, "integration_qa"),
        ]))

    def test_wrong_head_or_pr_never_reuses_the_records(self):
        with self.assertRaisesRegex(self.v32.ReviewRefused,
                                    "review_evidence_missing"):
            self.v32.verify_agent_release_reviews(
                self.items, pr_number=PR, head_sha="4" * 40,
                repository_owner="zsoltacsai")
        with self.assertRaisesRegex(self.v32.ReviewRefused,
                                    "review_evidence_missing"):
            self.v32.verify_agent_release_reviews(
                self.items, pr_number=502, head_sha=HEAD,
                repository_owner="zsoltacsai")
        with self.assertRaisesRegex(self.backend.DeployRefused,
                                    "review_evidence_missing"):
            self.backend._verify_agent_release_reviews_v3(
                self.items, pr_number=PR, head_sha="4" * 40,
                repository_owner="zsoltacsai")

    @unittest.skipUnless(RECEIPT.is_file(), "validation receipt is not available")
    def test_ci_and_merged_pr_bindings_are_the_exact_501_head_and_merge(self):
        receipt = json.loads(RECEIPT.read_text(encoding="utf-8"))
        self.assertEqual(receipt["result"], "HOLD")
        self.assertEqual(receipt["hold_reason"].split(" ", 1)[0],
                         "ledger")
        self.assertEqual(receipt["ledger"]["comments"], 1573)
        self.assertEqual(receipt["merged_pr"]["number"], PR)
        self.assertEqual(receipt["merged_pr"]["head_sha"], HEAD)
        self.assertEqual(receipt["merged_pr"]["base_sha"], BASE)
        self.assertEqual(receipt["merged_pr"]["merge_commit_sha"], MERGE)
        association = receipt["ci_association"]
        self.assertEqual(association["result"], "PASS")
        self.assertEqual(association["pr_head_sha"], HEAD)
        self.assertEqual(association["primary_sha"], MERGE)
        self.assertEqual(association["pr_head_branch"], "fix/ws-ghsa-37g9-w4hg-h9qr")
        self.assertEqual(association["pr_head_run"], 46734782731)
        self.assertEqual(association["pr_head_check_suite"], 126399211230)
        self.assertEqual(association["primary_push_run"], 46738662401)
        self.assertEqual(association["primary_check_suite"], 126409646646)
        self.assertEqual(receipt["head"], "6987da7dda1607d329e9a90af6ffcdd7f45e8ea4")
        self.assertEqual(len(receipt["published_comments"]), 4)
        self.assertTrue(all(item["match"] for item in receipt["published_comments"]))


if __name__ == "__main__":
    unittest.main(verbosity=2)
