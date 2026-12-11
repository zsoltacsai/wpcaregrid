"""Mutation checks for the B1 gate. No privileges or service required."""
import sys
import unittest
from tempfile import TemporaryDirectory
from unittest.mock import patch
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generations import CASES, RELEASES, verify
from prepare import pins
import confined


class EvidenceTest(unittest.TestCase):
    def test_only_new_kernel_denials_for_the_exact_process_and_profile(self):
        record = 'type=AVC msg=audit(1:1): apparmor="DENIED" profile="build" pid=42 name="/test" denied_mask="r"\n'
        with TemporaryDirectory() as tmp, patch.object(confined, "AUDIT", Path(tmp) / "audit.log"):
            confined.AUDIT.write_text(record + record.replace("DENIED", "ALLOWED")
                                      + record.replace("pid=42", "ppid=42") + record.replace("build", "deploy")
                                      + record.replace("AVC", "USER_AVC") + record)
            self.assertEqual(list(confined.audit_records(len(record), "build", 42)), [record])

    def test_file_open_masks(self):
        for requested, denied, valid in (("wc", "wc", True), ("w", "w", True), ("wc", "c", False),
                                         ("wc", "w", False), ("c", "c", False), ("r", "r", False)):
            line = (f' operation="open" name="/write-control" requested_mask="{requested}" '
                    f'denied_mask="{denied}" fsuid=33')
            with self.subTest(requested=requested, denied=denied):
                self.assertEqual(confined.denied_open(line, "/write-control", "w"), valid)
                self.assertFalse(confined.denied_open(line, "/other", "w"))
                self.assertEqual(confined.denied_open(line, "/write-control", "r"), requested == "r")

    def test_pins(self):
        pins()

    def test_reject_stale_mixed_or_empty_evidence(self):
        for case in CASES:
            sha, key, version = case
            evidence = dict(release=str(RELEASES / sha), version=version, uid=33, sapi="fpm-fcgi",
                            vendor=str(RELEASES / ".vendor-generations" / key / "vendor"),
                            classes=5, cached_classes=5, mixed=False)
            verify(evidence, case)
            other = CASES[1 - CASES.index(case)]
            for field, value in dict(release=str(RELEASES / other[0]), version=other[2],
                                     vendor=evidence["vendor"].replace(key, other[1]),
                                     mixed=True, classes=4, cached_classes=0, uid=0, sapi="cli").items():
                with self.subTest(field=field), self.assertRaises(RuntimeError):
                    verify({**evidence, field: value}, case)


if __name__ == "__main__":
    unittest.main()
