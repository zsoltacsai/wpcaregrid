"""Mutation checks for the B1 gate. No privileges or service required."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from generations import CASES, RELEASES, verify
from prepare import pins


class EvidenceTest(unittest.TestCase):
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
