#!/usr/bin/env python3
"""Owner-profile-aware acceptance table of helper 2.1.40; synthetic, no host claims."""
import importlib.util
import io
import os
import sys
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
spec = importlib.util.spec_from_file_location("owner_acceptance37", ROOT / "scripts/deployment_backend_v2_1_40.py")
B = importlib.util.module_from_spec(spec); sys.modules[spec.name] = B; spec.loader.exec_module(B)

HOST = "wpcaregrid.com"
PATHS = (("/up", 200), ("/hu", 200), ("/en", 200), ("/register", 404), ("/checkout", 404), ("/login", 404),
         ("/account", 404), ("/owner", 404), ("/operator", 404), ("/api", 404),
         ("/api/v1/connector/pair", 404), ("/stripe/webhook", 404), ("/staff/activate/synthetic-token", 404))


class Opener:
    def __init__(self, answers):
        self.answers = answers

    def open(self, request, timeout=0):
        path = request.full_url.removeprefix(f"https://{HOST}")
        code, location = self.answers[path]
        if code == 200:
            return mock.MagicMock(**{"__enter__.return_value.status": 200, "__enter__.return_value.read.return_value": b""})
        headers = Message()
        for value in ([location] if isinstance(location, str) else (location or [])):
            headers["Location"] = value
        raise urllib.error.HTTPError(request.full_url, code, "x", headers, io.BytesIO(b""))


class OwnerAcceptance(unittest.TestCase):
    def setUp(self):
        self.old = B.APPLICATION_HOST, B.PROFILE
        B.APPLICATION_HOST, B.PROFILE = HOST, "production"
        self.dir = tempfile.TemporaryDirectory()
        self.env = Path(self.dir.name) / ".env"
        self.profile = SimpleNamespace(
            name="production", test_only=False, shared_env_file=self.env, expected_owner_uid=os.getuid(),
            acceptance_urls=tuple((f"https://{HOST}{p}", s) for p, s in PATHS),
            protected_acceptance_urls=(), basic_auth_file=None)

    def tearDown(self):
        B.APPLICATION_HOST, B.PROFILE = self.old
        self.dir.cleanup()

    def write_env(self, text):
        self.env.write_text(text); os.chmod(self.env, 0o640)

    def answers(self, owner=(302, f"https://{HOST}/owner/login")):
        base = {p: (s, None) for p, s in PATHS}
        for path in ("/up", "/hu", "/en"):
            base[path] = (200, None)
        base["/owner"] = owner
        return base

    def accept(self, answers):
        return B._bounded_acceptance(self.profile, opener=Opener(answers))

    def test_marketing_only_keeps_owner_closed(self):
        self.write_env("MARKETING_RELEASE_PROFILE=marketing_only\n")
        self.assertEqual(dict(B._acceptance_table(self.profile))[f"https://{HOST}/owner"], 404)
        self.assertTrue(self.accept(self.answers((404, None)))[0])
        self.assertFalse(self.accept(self.answers())[0])

    def test_owner_profile_expects_exact_login_redirect_only(self):
        self.write_env("APP_ENV=production\nMARKETING_RELEASE_PROFILE=production_owner\n")
        self.assertEqual(dict(B._acceptance_table(self.profile))[f"https://{HOST}/owner"], 302)
        self.assertTrue(self.accept(self.answers())[0])
        for bad in ((404, None), (200, None), (302, "https://evil.example/owner/login"),
                    (302, f"https://{HOST}/owner"), (302, None),
                    (302, ["/owner/login", "https://evil.example/owner/login"])):
            self.assertFalse(self.accept(self.answers(bad))[0], bad)

    def test_owner_profile_does_not_open_any_other_route(self):
        self.write_env("MARKETING_RELEASE_PROFILE=production_owner\n")
        for path in ("/login", "/operator", "/account", "/staff/activate/synthetic-token", "/owner/customers"):
            if path == "/owner/customers":
                continue
            answers = self.answers(); answers[path] = (302, f"https://{HOST}/owner/login")
            self.assertFalse(self.accept(answers)[0], path)

    def test_ambiguous_or_unreadable_profile_stays_strict(self):
        for text in ("MARKETING_RELEASE_PROFILE=production_owner\nMARKETING_RELEASE_PROFILE=marketing_only\n",
                     "MARKETING_RELEASE_PROFILE=other\n", "", "#MARKETING_RELEASE_PROFILE=production_owner\n"):
            self.write_env(text)
            self.assertFalse(B._owner_surface_enabled(self.profile), text)
        for text in ('MARKETING_RELEASE_PROFILE="production_owner\n',
                     'MARKETING_RELEASE_PROFILE=production_owner\nexport MARKETING_RELEASE_PROFILE=marketing_only\n',
                     'OTHER="x\nMARKETING_RELEASE_PROFILE=production_owner\ny"\n',
                     '\ufeffMARKETING_RELEASE_PROFILE=production_owner\n',
                     ' MARKETING_RELEASE_PROFILE=production_owner\n',
                     'MARKETING_RELEASE_PROFILE="production_owner"\n',
                     'MARKETING_RELEASE_PROFILE=production_owner\nOTHER=x\rMARKETING_RELEASE_PROFILE=marketing_only\n',
                     'OTHER="x\\"\nMARKETING_RELEASE_PROFILE=production_owner\n',
                     'OTHER=a\x00b\nMARKETING_RELEASE_PROFILE=production_owner\n',
                     'OTHER=a\x0bb\nMARKETING_RELEASE_PROFILE=production_owner\n',
                     'MARKETING_RELEASE_PROFILE=production_owner\n#comment\rMARKETING_RELEASE_PROFILE=marketing_only\n',
                     'OTHER=x y\nMARKETING_RELEASE_PROFILE=production_owner\n',
                     'MARKETING_RELEASE_PROFILE=production_owner\nOTHER=x y\n',
                     'MARKETING_RELEASE_PROFILE=production_owner\n#c\x00\n',
                     "OTHER=can't\nMARKETING_RELEASE_PROFILE=production_owner\n",
                     'MARKETING_RELEASE_PROFILE=production_owner\nMARKETING_RELEASE_PROFILE=production_owner\n'):
            self.write_env(text)
            self.assertFalse(B._owner_surface_enabled(self.profile), text)
        self.write_env("A=b\r\nMARKETING_RELEASE_PROFILE=production_owner\r\n# c\n\nB=\"x y\"\n")
        self.assertTrue(B._owner_surface_enabled(self.profile))
        self.write_env("MARKETING_RELEASE_PROFILE=production_owner\n"); os.chmod(self.env, 0o644)
        self.assertFalse(B._owner_surface_enabled(self.profile))
        self.env.unlink()
        self.assertFalse(B._owner_surface_enabled(self.profile))

    def test_pilot_table_and_exact_account_redirect(self):
        self.write_env("MARKETING_RELEASE_PROFILE=production_owner\nPRODUCTION_PILOT_ENABLED=true\n")
        expected = dict(self.profile.acceptance_urls)
        expected.update({f"https://{HOST}/owner": 302, f"https://{HOST}/login": 200,
                         f"https://{HOST}/account": 302})
        self.assertEqual(dict(B._acceptance_table(self.profile)), expected)
        answers = self.answers()
        answers.update({"/login": (200, None), "/account": (302, f"https://{HOST}/login")})
        self.assertTrue(self.accept(answers)[0])
        for location in (None, "/login", "https://evil.example/login",
                         [f"https://{HOST}/login", f"https://{HOST}/login"]):
            bad = dict(answers); bad["/account"] = (302, location)
            self.assertFalse(self.accept(bad)[0], location)

    def test_pilot_pin_requires_canonical_true_and_owner(self):
        owner = "MARKETING_RELEASE_PROFILE=production_owner\n"
        strict = dict(self.profile.acceptance_urls)
        strict[f"https://{HOST}/owner"] = 302
        for pin in ("PRODUCTION_PILOT_ENABLED=true\nPRODUCTION_PILOT_ENABLED=true\n",
                    "PRODUCTION_PILOT_ENABLED=True\n", "PRODUCTION_PILOT_ENABLED=1\n",
                    'PRODUCTION_PILOT_ENABLED="true"\n', "export PRODUCTION_PILOT_ENABLED=true\n",
                    "\ufeffPRODUCTION_PILOT_ENABLED=true\n", "#PRODUCTION_PILOT_ENABLED=true\n",
                    'PRODUCTION_PILOT_ENABLED="x\nPRODUCTION_PILOT_ENABLED=true\ny"\n'):
            self.write_env(owner + pin)
            table = dict(B._acceptance_table(self.profile))
            self.assertEqual(table, strict, pin)
            self.assertEqual(table[f"https://{HOST}/login"], 404, pin)
            self.assertEqual(table[f"https://{HOST}/account"], 404, pin)
            self.assertFalse(B._pilot_surface_enabled(self.profile), pin)
        self.write_env("PRODUCTION_PILOT_ENABLED=true\n")
        self.assertEqual(B._acceptance_table(self.profile), self.profile.acceptance_urls)


    def test_test_profiles_are_never_owner_enabled(self):
        self.write_env("MARKETING_RELEASE_PROFILE=production_owner\n")
        self.profile.test_only = True
        self.assertFalse(B._owner_surface_enabled(self.profile))


if __name__ == "__main__":
    unittest.main()
