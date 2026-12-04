#!/usr/bin/env python3
"""Exact predecessor identity of the release activated by helper 2.1.38; synthetic."""
import hashlib, importlib.util, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("pred38", ROOT / "scripts/deployment_backend_v2_1_39.py")
B = importlib.util.module_from_spec(spec); sys.modules[spec.name] = B; spec.loader.exec_module(B)

APP, ART, HELPER = B._PRED_2138_APP, B._PRED_2138_ARTIFACT, B._PRED_2138_HELPER


class Predecessor(unittest.TestCase):
    def manifest(self, **over):
        m = dict(application_sha=APP, helper_version="2.1.38", helper_sha256=HELPER)
        m.update(over); return m

    def test_exact_release_is_accepted(self):
        self.assertTrue(B._release_helper_identity(self.manifest(), application_sha=APP, artifact_sha256=ART,
                                                   helper_artifact_sha256="f" * 64))

    def test_any_other_identity_is_refused(self):
        args = dict(application_sha=APP, artifact_sha256=ART, helper_artifact_sha256="f" * 64)
        for bad_manifest, over in [(dict(helper_sha256="a" * 64), {}), (dict(helper_version="2.1.34"), {}),
                                   (dict(application_sha="b" * 40), {}), (dict(installation_mode="BOOTSTRAP_EMPTY_V1"), {}),
                                   ({}, dict(artifact_sha256="c" * 64)), ({}, dict(application_sha="b" * 40))]:
            self.assertFalse(B._release_helper_identity(self.manifest(**bad_manifest), **{**args, **over}), (bad_manifest, over))

    def test_receipt_requires_exact_raw_digest(self):
        receipt = dict(helper_version="2.1.38", application_sha=APP, artifact_sha256=ART)
        self.assertFalse(B._receipt_helper_identity(receipt, b"foreign"))
        original = B._PRED_2138_RECEIPT
        raw = b'{"x":1}'
        try:
            B._PRED_2138_RECEIPT = hashlib.sha256(raw).hexdigest()
            self.assertTrue(B._receipt_helper_identity(receipt, raw))
            self.assertFalse(B._receipt_helper_identity(dict(receipt, application_sha="b" * 40), raw))
        finally:
            B._PRED_2138_RECEIPT = original
        self.assertTrue(B._receipt_helper_identity(dict(helper_version="2.1.39"), b"own"))


if __name__ == "__main__":
    unittest.main()
