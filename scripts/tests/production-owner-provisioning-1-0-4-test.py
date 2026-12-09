#!/usr/bin/env python3
import contextlib
import importlib.util
import io
from pathlib import Path
from types import SimpleNamespace
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
SPEC = importlib.util.spec_from_file_location('owner_provisioning', ROOT / 'deploy/production-owner-provisioning/1.0.4/provision.py')
M = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(M)


class OwnerProvisioning(unittest.TestCase):
    def test_real_adapter_uses_explicit_api_without_entrypoint_spoofing(self):
        spec = importlib.util.spec_from_file_location('owner_loader_adapter', ROOT / 'deploy/production-owner-provisioning/1.0.4/loader.py')
        loader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loader)
        import sys
        original = list(sys.argv)
        with patch.object(loader, '_require_root_console') as root, patch.object(loader, '_trusted_parent', side_effect=ValueError('trusted_chain_reached')):
            with self.assertRaisesRegex(ValueError, 'trusted_chain_reached'):
                loader.load_owner_profile()
            root.assert_called_once()
        self.assertEqual(sys.argv, original)
        self.assertFalse(hasattr(loader, 'main'))
        self.assertEqual(loader.ENTRYPOINT, Path('/usr/local/libexec/wpcaregrid-deploy/production/2.1.37/wpcaregrid-deploy-production-priv'))
        import hashlib
        self.assertEqual(hashlib.sha256((ROOT / 'deploy/production-owner-provisioning/1.0.4/loader.py').read_bytes()).hexdigest(), M.ENTRY_SHA256)

    def test_bad_release_is_refused_before_loading_helper(self):
        with patch.object(M, 'load_helper') as load:
            with self.assertRaisesRegex(ValueError, 'release_sha_invalid'):
                M.provision('../foreign')
            load.assert_not_called()

    def test_fixed_command_drops_identity_and_uses_only_deploy_profile(self):
        backend = SimpleNamespace(_production_cli_prefix=lambda u, g: ['setpriv', u, g], SECCOMP_AA_EXEC='aa-exec')
        environment = SimpleNamespace(DEPLOY_CLI_PROFILE='production-deploy', DEPLOY_CLI_EXECUTABLE='/usr/bin/php8.5')
        profile = SimpleNamespace(name='production', test_only=False, php_fpm_uid=33, php_fpm_gid=33)
        command = M.fixed_command(backend, environment, profile)
        self.assertEqual(command, ['setpriv', 'www-data', 'www-data', 'aa-exec', '-p', 'production-deploy', '--', '/usr/bin/php8.5', '-r', M.PHP])
        profile.test_only = True
        with self.assertRaises(ValueError):
            M.fixed_command(backend, environment, profile)

    def test_error_output_never_contains_child_secret(self):
        output = io.StringIO()
        with patch.object(M, 'provision', side_effect=ValueError('private-invitation-secret')), contextlib.redirect_stdout(output):
            self.assertEqual(M.main(['a' * 40]), 3)
        self.assertNotIn('private-invitation-secret', output.getvalue())

    def test_foreign_entry_bytes_never_execute(self):
        with patch.object(M, 'trusted_bytes', return_value=b'raise Exception("executed")'):
            with self.assertRaisesRegex(ValueError, 'entrypoint_pin_mismatch'):
                M.load_helper()

    def test_command_has_no_caller_email_password_or_custom_argv(self):
        self.assertIn("$email = $profile->ownerEmail();", M.PHP)
        self.assertIn("'--link-only' => true", M.PHP)
        self.assertIn('$existing->hasVerifiedEmail()', M.PHP)
        self.assertNotIn('$_GET', M.PHP)
        self.assertNotIn('$_SERVER', M.PHP)
        self.assertNotIn('getenv', M.PHP)


if __name__ == '__main__':
    unittest.main()
