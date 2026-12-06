#!/usr/bin/env python3
"""Operator-console-aware acceptance table of helper 2.1.40; synthetic, no host claims.

Default (console not pinned open) must equal helper 2.1.39 exactly. Only the canonical pins
MARKETING_RELEASE_PROFILE=production_owner, PRODUCTION_OPERATOR_CONSOLE_ENABLED=true and a
PRODUCTION_OPERATOR_SURFACES list naming websites_read switch anonymous GET /operator to one exact
302 redirect to https://wpcaregrid.com/operator/login. No other row changes.
"""
import importlib.util
import io
import os
import re
import sys
import tempfile
import unittest
import urllib.error
from email.message import Message
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]


def _load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec); sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


B = _load("operator_acceptance40", "scripts/deployment_backend_v2_1_40.py")
PREVIOUS = _load("operator_acceptance39", "scripts/deployment_backend_v2_1_39.py")

HOST = "wpcaregrid.com"
PATHS = (("/up", 200), ("/hu", 200), ("/en", 200), ("/register", 404), ("/checkout", 404), ("/login", 404),
         ("/account", 404), ("/owner", 404), ("/operator", 404), ("/api", 404),
         ("/api/v1/connector/pair", 404), ("/stripe/webhook", 404), ("/staff/activate/synthetic-token", 404))
OWNER = "MARKETING_RELEASE_PROFILE=production_owner\n"
PILOT = "PRODUCTION_PILOT_ENABLED=true\n"
CONSOLE = "PRODUCTION_OPERATOR_CONSOLE_ENABLED=true\n"
SURFACES = "PRODUCTION_OPERATOR_SURFACES=websites_read,backups_read,security_read\n"
OPEN = OWNER + CONSOLE + SURFACES
OPERATOR_URL = f"https://{HOST}/operator"
OPERATOR_LOGIN = f"https://{HOST}/operator/login"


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


class OperatorAcceptance(unittest.TestCase):
    def setUp(self):
        self.old = [(m, m.APPLICATION_HOST, m.PROFILE) for m in (B, PREVIOUS)]
        for module in (B, PREVIOUS):
            module.APPLICATION_HOST, module.PROFILE = HOST, "production"
        self.dir = tempfile.TemporaryDirectory()
        self.env = Path(self.dir.name) / ".env"
        self.profile = SimpleNamespace(
            name="production", test_only=False, shared_env_file=self.env, expected_owner_uid=os.getuid(),
            acceptance_urls=tuple((f"https://{HOST}{p}", s) for p, s in PATHS),
            protected_acceptance_urls=(), basic_auth_file=None)

    def tearDown(self):
        for module, host, profile in self.old:
            module.APPLICATION_HOST, module.PROFILE = host, profile
        self.dir.cleanup()

    def write_env(self, text):
        self.env.write_text(text); os.chmod(self.env, 0o640)

    def table(self):
        return dict(B._acceptance_table(self.profile))

    def owner_table(self, pilot=False):
        table = dict(self.profile.acceptance_urls)
        table[f"https://{HOST}/owner"] = 302
        if pilot:
            table.update({f"https://{HOST}/login": 200, f"https://{HOST}/account": 302})
        return table

    def answers(self, operator=(404, None), pilot=False):
        base = {p: (s, None) for p, s in PATHS}
        base["/owner"] = (302, f"https://{HOST}/owner/login")
        if pilot:
            base.update({"/login": (200, None), "/account": (302, f"https://{HOST}/login")})
        base["/operator"] = operator
        return base

    def accept(self, answers):
        return B._bounded_acceptance(self.profile, opener=Opener(answers))[0]

    # Default: the console is closed and /operator stays an empty 404, exactly as in 2.1.39.

    def test_default_closed_operator_is_404(self):
        for text in (OWNER, OWNER + PILOT, OWNER + CONSOLE, OWNER + SURFACES, ""):
            self.write_env(text)
            self.assertFalse(B._operator_surface_enabled(self.profile), text)
            self.assertEqual(self.table()[OPERATOR_URL], 404, text)
            pilot = PILOT in text
            if OWNER in text:
                self.assertTrue(self.accept(self.answers(pilot=pilot)), text)
                self.assertFalse(self.accept(self.answers((302, OPERATOR_LOGIN), pilot=pilot)), text)
                self.assertFalse(self.accept(self.answers((200, None), pilot=pilot)), text)

    def test_default_table_is_identical_to_helper_2_1_39(self):
        corpus = ("", OWNER, OWNER + PILOT, PILOT, "MARKETING_RELEASE_PROFILE=marketing_only\n",
                  OWNER + CONSOLE, OWNER + PILOT + CONSOLE, OWNER + SURFACES,
                  OWNER + "PRODUCTION_OPERATOR_CONSOLE_ENABLED=false\n" + SURFACES,
                  OWNER + "PRODUCTION_OPERATOR_CONSOLE_ENABLED=True\n" + SURFACES,
                  OWNER + PILOT + CONSOLE + "PRODUCTION_OPERATOR_SURFACES=backups_read\n",
                  CONSOLE + SURFACES, PILOT + CONSOLE + SURFACES,
                  OWNER + 'PRODUCTION_OPERATOR_CONSOLE_ENABLED="true\n' + SURFACES,
                  OWNER + PILOT + "PRODUCTION_OPERATOR_SURFACES=websites_read ,x\n" + CONSOLE)
        for text in corpus:
            self.write_env(text)
            self.assertFalse(B._operator_surface_enabled(self.profile), text)
            self.assertEqual(B._acceptance_table(self.profile), PREVIOUS._acceptance_table(self.profile), text)
            self.assertEqual(B._owner_surface_enabled(self.profile), PREVIOUS._owner_surface_enabled(self.profile), text)
            self.assertEqual(B._pilot_surface_enabled(self.profile), PREVIOUS._pilot_surface_enabled(self.profile), text)

    # Pinned open: exactly one expectation changes, with an exact Location.

    def test_pinned_open_expects_exact_operator_login_redirect(self):
        self.write_env(OPEN)
        self.assertTrue(B._operator_surface_enabled(self.profile))
        expected = self.owner_table(); expected[OPERATOR_URL] = 302
        self.assertEqual(self.table(), expected)
        self.assertTrue(self.accept(self.answers((302, OPERATOR_LOGIN))))
        for bad in ((404, None), (200, None), (302, None), (302, "/operator/login"),
                    (302, f"https://{HOST}/owner/login"), (302, f"https://{HOST}/login"),
                    (302, "https://evil.example/operator/login"), (302, f"http://{HOST}/operator/login"),
                    (302, f"https://{HOST}/operator/login?x=1"), (302, [OPERATOR_LOGIN, OPERATOR_LOGIN]),
                    (301, OPERATOR_LOGIN), (303, OPERATOR_LOGIN), (403, None), (401, None)):
            self.assertFalse(self.accept(self.answers(bad)), bad)

    def test_pinned_open_with_pilot_keeps_pilot_overrides(self):
        for text in (OWNER + PILOT + CONSOLE + SURFACES, CONSOLE + SURFACES + PILOT + OWNER):
            self.write_env(text)
            expected = self.owner_table(pilot=True); expected[OPERATOR_URL] = 302
            self.assertEqual(self.table(), expected, text)
            self.assertTrue(self.accept(self.answers((302, OPERATOR_LOGIN), pilot=True)), text)
            bad = self.answers((302, OPERATOR_LOGIN), pilot=True); bad["/account"] = (302, OPERATOR_LOGIN)
            self.assertFalse(self.accept(bad), text)

    def test_table_rows_never_change(self):
        for text in ("", OWNER, OWNER + PILOT, OPEN, OPEN + PILOT):
            self.write_env(text)
            self.assertEqual([url for url, _ in B._acceptance_table(self.profile)],
                             [url for url, _ in self.profile.acceptance_urls], text)

    def test_pinned_open_does_not_open_any_other_route(self):
        self.write_env(OPEN)
        table = self.table()
        for url, status in self.profile.acceptance_urls:
            if url != OPERATOR_URL:
                self.assertEqual(table[url], self.owner_table()[url], url)
        for path in ("/login", "/account", "/register", "/checkout", "/api", "/api/v1/connector/pair",
                     "/stripe/webhook", "/staff/activate/synthetic-token"):
            for answer in ((302, OPERATOR_LOGIN), (200, None)):
                answers = self.answers((302, OPERATOR_LOGIN)); answers[path] = answer
                self.assertFalse(self.accept(answers), (path, answer))
        for answer in ((404, None), (302, OPERATOR_LOGIN)):
            answers = self.answers((302, OPERATOR_LOGIN)); answers["/owner"] = answer
            self.assertFalse(self.accept(answers), answer)

    def test_owner_profile_is_required(self):
        for text in (CONSOLE + SURFACES, PILOT + CONSOLE + SURFACES,
                     "MARKETING_RELEASE_PROFILE=marketing_only\n" + CONSOLE + SURFACES,
                     OWNER + "MARKETING_RELEASE_PROFILE=production_owner\n" + CONSOLE + SURFACES):
            self.write_env(text)
            self.assertFalse(B._operator_surface_enabled(self.profile), text)
            self.assertEqual(B._acceptance_table(self.profile), self.profile.acceptance_urls, text)

    # Duplicated, malformed and mixed-case values stay strict.

    def test_console_flag_requires_one_canonical_true(self):
        for pin in ("PRODUCTION_OPERATOR_CONSOLE_ENABLED=True\n", "PRODUCTION_OPERATOR_CONSOLE_ENABLED=TRUE\n",
                    "PRODUCTION_OPERATOR_CONSOLE_ENABLED=1\n", "PRODUCTION_OPERATOR_CONSOLE_ENABLED=on\n",
                    "PRODUCTION_OPERATOR_CONSOLE_ENABLED=yes\n", "PRODUCTION_OPERATOR_CONSOLE_ENABLED=\n",
                    'PRODUCTION_OPERATOR_CONSOLE_ENABLED="true"\n', "PRODUCTION_OPERATOR_CONSOLE_ENABLED='true'\n",
                    "PRODUCTION_OPERATOR_CONSOLE_ENABLED=(true)\n", "PRODUCTION_OPERATOR_CONSOLE_ENABLED=false\n",
                    "production_operator_console_enabled=true\n", "#PRODUCTION_OPERATOR_CONSOLE_ENABLED=true\n",
                    CONSOLE + CONSOLE, CONSOLE + "PRODUCTION_OPERATOR_CONSOLE_ENABLED=false\n",
                    "PRODUCTION_OPERATOR_CONSOLE_ENABLED=false\n" + CONSOLE):
            self.write_env(OWNER + PILOT + pin + SURFACES)
            self.assertFalse(B._operator_surface_enabled(self.profile), pin)
            self.assertEqual(self.table(), self.owner_table(pilot=True), pin)
            self.assertTrue(B._pilot_surface_enabled(self.profile), pin)

    def test_ambiguous_console_syntax_keeps_the_whole_strict_table(self):
        # As in 2.1.39, a line the canonical grammar cannot read makes the whole file ambiguous.
        for pin in ("export PRODUCTION_OPERATOR_CONSOLE_ENABLED=true\n", " PRODUCTION_OPERATOR_CONSOLE_ENABLED=true\n",
                    "PRODUCTION_OPERATOR_CONSOLE_ENABLED=true \n", 'PRODUCTION_OPERATOR_CONSOLE_ENABLED="true\n',
                    "PRODUCTION_OPERATOR_CONSOLE_ENABLED=tr\\ue\n", "PRODUCTION_OPERATOR_CONSOLE_ENABLED=true\x0b\n",
                    "﻿PRODUCTION_OPERATOR_CONSOLE_ENABLED=true\n",
                    'OTHER="x\nPRODUCTION_OPERATOR_CONSOLE_ENABLED=true\ny"\n'):
            self.write_env(OWNER + PILOT + pin + SURFACES)
            self.assertFalse(B._operator_surface_enabled(self.profile), pin)
            self.assertEqual(B._acceptance_table(self.profile), self.profile.acceptance_urls, pin)

    def test_surface_list_requires_one_canonical_list_naming_websites_read(self):
        for surfaces in ("", "PRODUCTION_OPERATOR_SURFACES=\n", "PRODUCTION_OPERATOR_SURFACES=backups_read,security_read\n",
                         "PRODUCTION_OPERATOR_SURFACES=Websites_read\n", "PRODUCTION_OPERATOR_SURFACES=WEBSITES_READ\n",
                         "PRODUCTION_OPERATOR_SURFACES=websites_read,websites_read\n",
                         "PRODUCTION_OPERATOR_SURFACES=websites_read,\n", "PRODUCTION_OPERATOR_SURFACES=,websites_read\n",
                         "PRODUCTION_OPERATOR_SURFACES=backups_read,,websites_read\n",
                         "PRODUCTION_OPERATOR_SURFACES=websites_read;backups_read\n",
                         "PRODUCTION_OPERATOR_SURFACES=websites_reads\n", "PRODUCTION_OPERATOR_SURFACES=websites\n",
                         'PRODUCTION_OPERATOR_SURFACES="websites_read"\n', "PRODUCTION_OPERATOR_SURFACES='websites_read'\n",
                         "#PRODUCTION_OPERATOR_SURFACES=websites_read\n", "PRODUCTION_OPERATOR_SURFACE=websites_read\n",
                         "PRODUCTION_OPERATOR_SURFACES=websites_read\nPRODUCTION_OPERATOR_SURFACES=websites_read\n",
                         "PRODUCTION_OPERATOR_SURFACES=websites_read\nPRODUCTION_OPERATOR_SURFACES=backups_read\n"):
            self.write_env(OWNER + CONSOLE + surfaces)
            self.assertFalse(B._operator_surface_enabled(self.profile), surfaces)
            self.assertEqual(self.table(), self.owner_table(), surfaces)
        for surfaces in ("PRODUCTION_OPERATOR_SURFACES=websites_read\n",
                         "PRODUCTION_OPERATOR_SURFACES=security_read,websites_read\n",
                         "PRODUCTION_OPERATOR_SURFACES=unknown_name,websites_read\n"):
            self.write_env(OWNER + CONSOLE + surfaces)
            self.assertTrue(B._operator_surface_enabled(self.profile), surfaces)
            self.assertEqual(self.table()[OPERATOR_URL], 302, surfaces)

    def test_unreadable_env_stays_strict(self):
        self.write_env(OPEN); os.chmod(self.env, 0o644)
        self.assertFalse(B._operator_surface_enabled(self.profile))
        self.assertEqual(B._acceptance_table(self.profile), self.profile.acceptance_urls)
        self.env.unlink()
        self.assertFalse(B._operator_surface_enabled(self.profile))
        self.write_env(OPEN)
        self.profile.test_only = True
        self.assertFalse(B._operator_surface_enabled(self.profile))
        self.assertEqual(B._acceptance_table(self.profile), self.profile.acceptance_urls)

    def test_duplicated_operator_row_is_refused(self):
        self.write_env(OPEN)
        self.profile.acceptance_urls += ((OPERATOR_URL, 404),)
        with self.assertRaises(B.DeployRefused):
            B._acceptance_table(self.profile)

    # The application must keep the names this helper reads (PR 2 creates the class).

    def test_application_contract_when_console_class_exists(self):
        source = ROOT / "app/Release/ProductionOperatorConsole.php"
        if not source.exists():
            self.skipTest("App\\Release\\ProductionOperatorConsole not in this tree yet")
        config = (ROOT / "config/marketing_release.php").read_text()
        php = source.read_text()
        self.assertIn(B.OPERATOR_CONSOLE_ENV_KEY, config)
        self.assertIn(B.OPERATOR_SURFACES_ENV_KEY, config)
        self.assertIn(f"'{B.OPERATOR_DASHBOARD_SURFACE}'", php)
        self.assertIsNotNone(re.search(r"~\^/operator\$~D", php))


if __name__ == "__main__":
    unittest.main()
