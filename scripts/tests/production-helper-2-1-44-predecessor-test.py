#!/usr/bin/env python3
"""Predecessor identities of helper 2.1.44 (earlier exact pins kept, exact measured live 2.1.43 release); synthetic."""
import hashlib, importlib.util, sys, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("pred38", ROOT / "scripts/deployment_backend_v2_1_44.py")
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
        self.assertTrue(B._receipt_helper_identity(dict(helper_version="2.1.44"), b"own"))

    def test_release_built_by_2139_needs_an_exact_measured_pin(self):
        # Only the one 2.1.39-built release measured read-only on the production host is pinned
        # (docs/PRODUCTION_HELPER_INSTALL_2_1_44.md); every other 2.1.39-built release stays refused.
        manifest = dict(application_sha="a" * 40, helper_version="2.1.39", helper_sha256=HELPER_2139)
        self.assertFalse(B._release_helper_identity(manifest, application_sha="a" * 40,
                                                    artifact_sha256="b" * 64, helper_artifact_sha256="f" * 64))
        receipt = dict(helper_version="2.1.39", application_sha="a" * 40, artifact_sha256="b" * 64)
        self.assertFalse(B._receipt_helper_identity(receipt, b"{}"))
        self.assertEqual(sorted(name for name in vars(B) if name.startswith("_PRED_2139")),
                         ["_PRED_2139_APP", "_PRED_2139_ARTIFACT", "_PRED_2139_HELPER", "_PRED_2139_RECEIPT"])


    def test_release_built_by_2140_needs_an_exact_measured_pin(self):
        # Only the one 2.1.40-built release measured read-only on the production host is pinned
        # (docs/PRODUCTION_HELPER_INSTALL_2_1_44.md); every other 2.1.40-built release stays refused.
        manifest = dict(application_sha="a" * 40, helper_version="2.1.40", helper_sha256=HELPER_2140)
        self.assertFalse(B._release_helper_identity(manifest, application_sha="a" * 40,
                                                    artifact_sha256="b" * 64, helper_artifact_sha256="f" * 64))
        receipt = dict(helper_version="2.1.40", application_sha="a" * 40, artifact_sha256="b" * 64)
        self.assertFalse(B._receipt_helper_identity(receipt, b"{}"))
        # The measured application with any other artifact is refused too.
        manifest = dict(application_sha=APP_2140, helper_version="2.1.40", helper_sha256=HELPER_2140)
        self.assertFalse(B._release_helper_identity(manifest, application_sha=APP_2140,
                                                    artifact_sha256="b" * 64, helper_artifact_sha256="f" * 64))
        self.assertFalse(B._receipt_helper_identity(dict(receipt, application_sha=APP_2140), b"{}"))
        self.assertEqual(sorted(name for name in vars(B) if name.startswith("_PRED_2140")),
                         ["_PRED_2140_APP", "_PRED_2140_ARTIFACT", "_PRED_2140_HELPER", "_PRED_2140_RECEIPT"])

    def test_2141_pins_the_n0_measured_tuple_and_requires_the_entire_tuple(self):
        import json
        from unittest.mock import patch
        self.assertEqual(sorted(name for name in vars(B) if name.startswith("_PRED_2141")),
                         ["_PRED_2141_APP", "_PRED_2141_ARTIFACT", "_PRED_2141_HELPER", "_PRED_2141_RECEIPT"])
        prior = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.41.json").read_text())
        self.assertEqual(B._PRED_2141_HELPER, prior["helper_artifact_sha256"])
        self.assertEqual(B._PRED_2141_ARTIFACT, "6cac34f396e42ae9a1d9168a8cc2bc2739b06a41af4442777f48c5b3b80f691c")
        app = "4f70acf9c017d75468756d5c53302a6511069a88"
        manifest = dict(application_sha=app, helper_version="2.1.41", helper_sha256=B._PRED_2141_HELPER)
        raw = b"synthetic"
        def accepted(artifact, **over):
            return B._release_helper_identity(dict(manifest, **over), application_sha=app,
                                               artifact_sha256=artifact, helper_artifact_sha256="b" * 64)
        receipt = dict(helper_version="2.1.41", application_sha=app, artifact_sha256="a" * 64)
        with patch.object(B, "_PRED_2141_RECEIPT", hashlib.sha256(raw).hexdigest()):
            for value in (None, "a" * 64):
                self.assertFalse(accepted(value))
                self.assertFalse(B._receipt_helper_identity(dict(receipt, artifact_sha256=value), raw))
            with patch.object(B, "_PRED_2141_ARTIFACT", "a" * 64):
                self.assertTrue(accepted("a" * 64))
                self.assertFalse(accepted("c" * 64))
                for over in (dict(application_sha="f" * 40), dict(helper_sha256="0" * 64),
                             dict(installation_mode="BOOTSTRAP_EMPTY_V1")):
                    self.assertFalse(accepted("a" * 64, **over))
                self.assertTrue(B._receipt_helper_identity(receipt, raw))
                self.assertFalse(B._receipt_helper_identity(receipt, raw + b"x"))
                self.assertFalse(B._receipt_helper_identity(dict(receipt, application_sha="1" * 40), raw))
                self.assertFalse(B._receipt_helper_identity(dict(receipt, artifact_sha256="2" * 64), raw))


APP_2139 = "8b63f36aa404113b756633a081d87cb2c91c44d1"
ART_2139 = "17d6436d85ce13e6f431f45afe32a62e88f1fbb76a05faba36bb3a9eef2dade4"
HELPER_2139 = "5174ab784242ed527b4584bf48860437413693c78e6d517dc4e0ab479b0a627a"
RECEIPT_2139 = "be8bb38bc9d4deb6786d77ca061e0e5f6ca7b9dc30328cdc42ea88cafdf517d6"


class Predecessor2139(unittest.TestCase):
    def manifest(self, **over):
        m = dict(application_sha=APP_2139, helper_version="2.1.39", helper_sha256=HELPER_2139,
                 helper_contract="wpcaregrid-deployment-profile-v2.2")
        m.update(over); return m

    def args(self, **over):
        return {**dict(application_sha=APP_2139, artifact_sha256=ART_2139, helper_artifact_sha256="f" * 64), **over}

    def test_pins_are_the_measured_host_values(self):
        self.assertEqual((B._PRED_2139_APP, B._PRED_2139_ARTIFACT, B._PRED_2139_HELPER, B._PRED_2139_RECEIPT),
                         (APP_2139, ART_2139, HELPER_2139, RECEIPT_2139))
        # The building helper is the reviewed 2.1.39 artifact pinned in its own manifest.
        import json
        m = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.39.json").read_text())
        self.assertEqual(m["helper_artifact_sha256"], HELPER_2139)
        self.assertEqual(m["compatibility_contract"], B.HELPER_CONTRACT)

    def test_exact_release_is_accepted(self):
        self.assertTrue(B._release_helper_identity(self.manifest(), **self.args()))

    def test_changed_release_identity_is_refused(self):
        for bad_manifest, over in [
                ({}, dict(application_sha="b" * 40)),                      # changed application sha (caller)
                (dict(application_sha="b" * 40), {}),                      # changed application sha (manifest)
                (dict(application_sha="b" * 40), dict(application_sha="b" * 40)),  # a different 2.1.39 release
                ({}, dict(artifact_sha256="c" * 64)),                      # changed artifact sha
                (dict(helper_sha256="d" * 64), {}),                        # changed building helper sha
                (dict(helper_sha256=B._PRED_2138_HELPER), {}),
                (dict(helper_version="2.1.38"), {}),
                (dict(helper_version="2.1.44"), {}),
                (dict(installation_mode="BOOTSTRAP_EMPTY_V1"), {})]:
            self.assertFalse(B._release_helper_identity(self.manifest(**bad_manifest), **self.args(**over)),
                             (bad_manifest, over))
        # The 2.1.39 identity never crosses with the 2.1.38 one.
        self.assertFalse(B._release_helper_identity(self.manifest(), **self.args(artifact_sha256=B._PRED_2138_ARTIFACT)))
        self.assertFalse(B._release_helper_identity(self.manifest(application_sha=B._PRED_2138_APP),
                                                    **self.args(application_sha=B._PRED_2138_APP)))

    def test_receipt_requires_exact_raw_digest(self):
        receipt = dict(helper_version="2.1.39", application_sha=APP_2139, artifact_sha256=ART_2139)
        self.assertFalse(B._receipt_helper_identity(receipt, b"foreign"))
        original = B._PRED_2139_RECEIPT
        raw = b'{"result":"PASS"}'
        try:
            B._PRED_2139_RECEIPT = hashlib.sha256(raw).hexdigest()
            self.assertTrue(B._receipt_helper_identity(receipt, raw))
            self.assertFalse(B._receipt_helper_identity(receipt, raw + b"\n"))          # changed receipt sha
            self.assertFalse(B._receipt_helper_identity(dict(receipt, application_sha="b" * 40), raw))
            self.assertFalse(B._receipt_helper_identity(dict(receipt, artifact_sha256="c" * 64), raw))
            self.assertFalse(B._receipt_helper_identity(dict(receipt, helper_version="2.1.38"), raw))
            self.assertFalse(B._receipt_helper_identity(
                dict(receipt, application_sha="b" * 40, artifact_sha256="c" * 64), raw))  # different 2.1.39 release
        finally:
            B._PRED_2139_RECEIPT = original
        self.assertEqual(B._PRED_2139_RECEIPT, RECEIPT_2139)



APP_2140 = "4b4e9ba88899c157184d63951cee6d7f70c6f992"
ART_2140 = "d4469f75ad3331b261e4f0f14b8fd741fd949c6b19a6095efba74c5c1b7f1a90"
HELPER_2140 = "e9e518087f5a6a81e250fbc252bc9a0239c36bf85a07c2c284a53bfde0ef8d5b"
RECEIPT_2140 = "cd43621217c7e797915d8239b7427c9d467f3102851ace279983df2d7d7c0269"


class Predecessor2140(unittest.TestCase):
    def manifest(self, **over):
        m = dict(application_sha=APP_2140, helper_version="2.1.40", helper_sha256=HELPER_2140,
                 helper_contract="wpcaregrid-deployment-profile-v2.2")
        m.update(over); return m

    def args(self, **over):
        return {**dict(application_sha=APP_2140, artifact_sha256=ART_2140, helper_artifact_sha256="f" * 64), **over}

    def test_pins_are_the_measured_host_values(self):
        self.assertEqual((B._PRED_2140_APP, B._PRED_2140_ARTIFACT, B._PRED_2140_HELPER, B._PRED_2140_RECEIPT),
                         (APP_2140, ART_2140, HELPER_2140, RECEIPT_2140))
        # The building helper is the reviewed 2.1.40 artifact pinned in its own manifest.
        import json
        m = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.40.json").read_text())
        self.assertEqual(m["helper_artifact_sha256"], HELPER_2140)
        self.assertEqual(m["compatibility_contract"], B.HELPER_CONTRACT)
        # It is a predecessor, never this helper's own artifact.
        own = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.44.json").read_text())
        self.assertNotEqual(own["helper_artifact_sha256"], HELPER_2140)

    def test_exact_release_is_accepted(self):
        self.assertTrue(B._release_helper_identity(self.manifest(), **self.args()))

    def test_changed_release_identity_is_refused(self):
        for bad_manifest, over in [
                ({}, dict(application_sha="b" * 40)),                      # changed application sha (caller)
                (dict(application_sha="b" * 40), {}),                      # changed application sha (manifest)
                (dict(application_sha="b" * 40), dict(application_sha="b" * 40)),  # a different 2.1.40 release
                ({}, dict(artifact_sha256="c" * 64)),                      # changed artifact sha
                (dict(helper_sha256="d" * 64), {}),                        # changed building helper sha
                (dict(helper_sha256=B._PRED_2139_HELPER), {}),
                (dict(helper_version="2.1.39"), {}),
                (dict(helper_version="2.1.44"), {}),
                (dict(installation_mode="BOOTSTRAP_EMPTY_V1"), {})]:
            self.assertFalse(B._release_helper_identity(self.manifest(**bad_manifest), **self.args(**over)),
                             (bad_manifest, over))
        # The 2.1.40 identity never crosses with the 2.1.39 or 2.1.38 one.
        for app, art in [(B._PRED_2139_APP, B._PRED_2139_ARTIFACT), (B._PRED_2138_APP, B._PRED_2138_ARTIFACT)]:
            self.assertFalse(B._release_helper_identity(self.manifest(), **self.args(artifact_sha256=art)))
            self.assertFalse(B._release_helper_identity(self.manifest(application_sha=app),
                                                        **self.args(application_sha=app)))
            self.assertFalse(B._release_helper_identity(self.manifest(application_sha=app),
                                                        **self.args(application_sha=app, artifact_sha256=art)))
        self.assertFalse(B._release_helper_identity(
            dict(application_sha=B._PRED_2139_APP, helper_version="2.1.39", helper_sha256=HELPER_2140),
            **self.args(application_sha=B._PRED_2139_APP, artifact_sha256=B._PRED_2139_ARTIFACT)))

    def test_receipt_requires_exact_raw_digest(self):
        receipt = dict(helper_version="2.1.40", application_sha=APP_2140, artifact_sha256=ART_2140)
        self.assertFalse(B._receipt_helper_identity(receipt, b"foreign"))
        original = B._PRED_2140_RECEIPT
        raw = b'{"result":"PASS"}'
        try:
            B._PRED_2140_RECEIPT = hashlib.sha256(raw).hexdigest()
            self.assertTrue(B._receipt_helper_identity(receipt, raw))
            self.assertFalse(B._receipt_helper_identity(receipt, raw + b"\n"))          # changed receipt sha
            self.assertFalse(B._receipt_helper_identity(dict(receipt, application_sha="b" * 40), raw))
            self.assertFalse(B._receipt_helper_identity(dict(receipt, artifact_sha256="c" * 64), raw))
            self.assertFalse(B._receipt_helper_identity(dict(receipt, helper_version="2.1.39"), raw))
            self.assertFalse(B._receipt_helper_identity(
                dict(receipt, application_sha="b" * 40, artifact_sha256="c" * 64), raw))  # different 2.1.40 release
            # The measured 2.1.39 release under a 2.1.40 receipt label is not the 2.1.40 identity.
            self.assertFalse(B._receipt_helper_identity(
                dict(receipt, application_sha=B._PRED_2139_APP, artifact_sha256=B._PRED_2139_ARTIFACT), raw))
        finally:
            B._PRED_2140_RECEIPT = original
        self.assertEqual(B._PRED_2140_RECEIPT, RECEIPT_2140)


class Predecessor2142(unittest.TestCase):
    """The only 2.1.42-built release this helper still recognises."""

    def setUp(self):
        import json
        self.prior = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.42.json").read_text())
        self.app, self.art = B._PRED_2142_APP, B._PRED_2142_ARTIFACT

    def accepted(self, manifest=None, **over):
        base = dict(application_sha=self.app, helper_version="2.1.42", helper_sha256=B._PRED_2142_HELPER)
        args = dict(application_sha=self.app, artifact_sha256=self.art, helper_artifact_sha256="f" * 64)
        return B._release_helper_identity({**base, **(manifest or {})}, **{**args, **over})

    def test_pins_match_the_reviewed_helper_and_manifest(self):
        self.assertEqual(B._PRED_2142_HELPER, self.prior["helper_artifact_sha256"])

    def test_only_the_exact_release_is_accepted(self):
        self.assertTrue(self.accepted())
        for manifest, over in [
                (dict(application_sha="b" * 40), {}), (dict(helper_sha256="d" * 64), {}),
                (dict(helper_version="2.1.41"), {}), (dict(helper_version="2.1.44"), {}),
                (dict(installation_mode="BOOTSTRAP_EMPTY_V1"), {}),
                ({}, dict(artifact_sha256="c" * 64)), ({}, dict(application_sha="b" * 40)),
                (dict(application_sha="b" * 40), dict(application_sha="b" * 40))]:
            self.assertFalse(self.accepted(manifest, **over), (manifest, over))

    def test_receipt_requires_the_entire_tuple(self):
        from unittest.mock import patch
        raw = b'{"result":"PASS"}'
        receipt = dict(helper_version="2.1.42", application_sha=self.app, artifact_sha256=self.art)
        self.assertFalse(B._receipt_helper_identity(receipt, raw))
        with patch.object(B, "_PRED_2142_RECEIPT", hashlib.sha256(raw).hexdigest()):
            self.assertTrue(B._receipt_helper_identity(receipt, raw))
            self.assertFalse(B._receipt_helper_identity(receipt, raw + b"\n"))
            for change in (dict(application_sha="b" * 40), dict(artifact_sha256="c" * 64), dict(helper_version="2.1.41")):
                self.assertFalse(B._receipt_helper_identity({**receipt, **change}, raw), change)


class Predecessor2143(unittest.TestCase):
    """The live release: the only 2.1.43-built release this helper may take over."""

    def setUp(self):
        import json
        self.prior = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.43.json").read_text())
        self.own = json.loads((ROOT / "deploy/release-manifests/production-deployment-helper-2.1.44.json").read_text())
        self.app, self.art = B._PRED_2143_APP, B._PRED_2143_ARTIFACT

    def accepted(self, manifest=None, **over):
        base = dict(application_sha=self.app, helper_version="2.1.43", helper_sha256=B._PRED_2143_HELPER)
        args = dict(application_sha=self.app, artifact_sha256=self.art, helper_artifact_sha256="f" * 64)
        return B._release_helper_identity({**base, **(manifest or {})}, **{**args, **over})

    def test_pins_match_the_reviewed_helper_and_manifest(self):
        self.assertEqual(B._PRED_2143_HELPER, self.prior["helper_artifact_sha256"])
        self.assertEqual(self.own["live_predecessor"], {
            "helper_version": "2.1.43", "application_sha": self.app, "artifact_sha256": self.art,
            "receipt_sha256": B._PRED_2143_RECEIPT})

    def test_only_the_exact_release_is_accepted(self):
        self.assertTrue(self.accepted())
        for manifest, over in [
                (dict(application_sha="b" * 40), {}), (dict(helper_sha256="d" * 64), {}),
                (dict(helper_version="2.1.42"), {}), (dict(helper_version="2.1.44"), {}),
                (dict(installation_mode="BOOTSTRAP_EMPTY_V1"), {}),
                ({}, dict(artifact_sha256="c" * 64)), ({}, dict(application_sha="b" * 40)),
                (dict(application_sha="b" * 40), dict(application_sha="b" * 40))]:
            self.assertFalse(self.accepted(manifest, **over), (manifest, over))

    def test_receipt_requires_the_entire_tuple(self):
        from unittest.mock import patch
        raw = b'{"result":"PASS"}'
        receipt = dict(helper_version="2.1.43", application_sha=self.app, artifact_sha256=self.art)
        self.assertFalse(B._receipt_helper_identity(receipt, raw))
        with patch.object(B, "_PRED_2143_RECEIPT", hashlib.sha256(raw).hexdigest()):
            self.assertTrue(B._receipt_helper_identity(receipt, raw))
            self.assertFalse(B._receipt_helper_identity(receipt, raw + b"\n"))
            for change in (dict(application_sha="b" * 40), dict(artifact_sha256="c" * 64), dict(helper_version="2.1.42")):
                self.assertFalse(B._receipt_helper_identity({**receipt, **change}, raw), change)

    def test_v2_bridge_bytes_equal_those_of_the_live_helper(self):
        from types import SimpleNamespace
        spec = importlib.util.spec_from_file_location("backend43", ROOT / "scripts/deployment_backend_v2_1_43.py")
        old = importlib.util.module_from_spec(spec); sys.modules[spec.name] = old; spec.loader.exec_module(old)
        releases = Path("/var/www/wpcaregrid-production/releases")
        profile = SimpleNamespace(releases_dir=releases, vendor_generations_dir=releases / ".vendor-generations")
        self.assertEqual(B._vendor_bridge_bytes_v2(profile, "a" * 64), old._vendor_bridge_bytes_v2(profile, "a" * 64))


if __name__ == "__main__":
    unittest.main()
