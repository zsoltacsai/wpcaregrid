#!/usr/bin/env python3
"""Tests for scripts/key-custody/*: exit codes, and that no key material is ever printed."""
import base64, json, os, re, secrets, shutil, subprocess, sys, tempfile, unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
CONNECTOR = ROOT / "scripts/key-custody/verify-connector-key.php"
BACKUP = ROOT / "scripts/key-custody/verify-backup-key.php"
KEYGEN = ROOT / "scripts/connector/keygen.php"

# Mirrors PlatformBackupCryptography::encryptFile (framing: 4-byte BE length + ciphertext).
ENCRYPT = r'''<?php
[$src,$dst,$keyB64]=array_slice($argv,1); $key=base64_decode($keyB64,true);
[$s,$h]=sodium_crypto_secretstream_xchacha20poly1305_init_push($key);
$o=fopen($dst,'wb'); fwrite($o,"WPCG-PLATFORM-BACKUP\x01\n".$h);
$in=fopen($src,'rb');
while(!feof($in)){$p=fread($in,1048576); if($p===''||$p===false){continue;}
$c=sodium_crypto_secretstream_xchacha20poly1305_push($s,$p,'',SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_MESSAGE);
fwrite($o,pack('N',strlen($c)).$c);}
$c=sodium_crypto_secretstream_xchacha20poly1305_push($s,'','',SODIUM_CRYPTO_SECRETSTREAM_XCHACHA20POLY1305_TAG_FINAL);
fwrite($o,pack('N',strlen($c)).$c); fclose($o);
'''


def run(*args):
    p = subprocess.run(["php", *map(str, args)], capture_output=True, text=True)
    return p.returncode, p.stdout + p.stderr


class KeyCustodyTest(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp())
        self.addCleanup(lambda: subprocess.run(["rm", "-rf", str(self.tmp)]))

    def write(self, name, content, mode=0o600):
        path = self.tmp / name
        path.write_text(content)
        path.chmod(mode)
        return path

    # ---- connector key
    def connector_fixture(self):
        key = self.tmp / "connector.key"
        code, out = run(KEYGEN, key)
        self.assertEqual(code, 0)
        public = out.strip()
        pins = self.write("pins.json", json.dumps({"keys": [public]}))
        return key, pins, public

    def test_connector_key_ok_and_silent(self):
        key, pins, public = self.connector_fixture()
        code, out = run(CONNECTOR, key, "--pins", pins)
        self.assertEqual(code, 0, out)
        secret = key.read_text().strip()
        self.assertNotIn(secret, out)
        self.assertNotIn(secret[:20], out)
        fp = __import__("hashlib").sha256(base64.b64decode(public)).hexdigest()
        self.assertIn(fp, out)
        self.assertEqual(run(CONNECTOR, key, "--pins", pins, "--expect-fingerprint", fp)[0], 0)
        self.assertEqual(run(CONNECTOR, key, "--pins", pins, "--expect-fingerprint", "0" * 64)[0], 5)

    def test_connector_key_not_pinned(self):
        key, _, _ = self.connector_fixture()
        other = self.tmp / "other.key"
        _, other_public = run(KEYGEN, other)
        pins = self.write("other-pins.json", json.dumps({"keys": [other_public.strip()]}))
        self.assertEqual(run(CONNECTOR, key, "--pins", pins)[0], 5)

    def test_connector_key_bad_inputs(self):
        _, pins, _ = self.connector_fixture()
        self.assertEqual(run(CONNECTOR, self.write("junk.key", "not a key\n"), "--pins", pins)[0], 4)
        self.assertEqual(run(CONNECTOR, self.write("short.key", base64.b64encode(os.urandom(32)).decode()), "--pins", pins)[0], 4)
        self.assertEqual(run(CONNECTOR, self.tmp / "missing.key", "--pins", pins)[0], 3)
        self.assertEqual(run(CONNECTOR)[0], 2)
        if os.name == "posix":
            loose = self.write("loose.key", base64.b64encode(os.urandom(64)).decode(), 0o644)
            self.assertEqual(run(CONNECTOR, loose, "--pins", pins)[0], 3)

    def test_connector_inconsistent_secret_rejected(self):
        _, pins, _ = self.connector_fixture()
        # random 64 bytes: public half does not match the seed
        bogus = self.write("bogus.key", base64.b64encode(os.urandom(64)).decode())
        self.assertEqual(run(CONNECTOR, bogus, "--pins", pins)[0], 4)

    def test_repo_pin_file_is_well_formed(self):
        pins = json.loads((ROOT / "wordpress/wp-caregrid-connector/update-keys.json").read_text())
        # 1..N so the documented dual-pin rotation release stays valid.
        self.assertGreaterEqual(len(pins["keys"]), 1)
        fingerprints = set()
        for key in pins["keys"]:
            raw = base64.b64decode(key, validate=True)
            self.assertEqual(len(raw), 32)
            fingerprints.add(__import__("hashlib").sha256(raw).hexdigest())
        # The exact production pin (and its fingerprint) is asserted by
        # tests/Feature/Connector/ConnectorUpdateKeysTest.php; this helper test deliberately
        # does not hard-code it, so a rotation release only changes that one test.
        self.assertEqual(len(fingerprints), len(pins["keys"]), "duplicate pin")

    # ---- backup keys
    def test_sse_c_key(self):
        hexkey = secrets.token_hex(32)
        f = self.write("sse.key", hexkey + "\n")
        code, out = run(BACKUP, "sse-c", f)
        self.assertEqual(code, 0, out)
        self.assertNotIn(hexkey, out)
        kcv = out.strip().split()[-1]
        self.assertEqual(run(BACKUP, "sse-c", f, "--expect-kcv", kcv)[0], 0)
        self.assertEqual(run(BACKUP, "sse-c", f, "--expect-kcv", "0" * 12)[0], 5)
        self.assertEqual(run(BACKUP, "sse-c", self.write("short.key", "abcd"))[0], 4)
        self.assertEqual(run(BACKUP, "sse-c", self.write("nothex.key", "z" * 64))[0], 4)
        self.assertEqual(run(BACKUP, "sse-c", self.tmp / "missing")[0], 3)

    def test_sse_c_raw(self):
        hexkey = secrets.token_hex(32)
        f = self.write("sse.key", hexkey)
        raw = self.tmp / "raw.bin"
        code, out = run(BACKUP, "sse-c-raw", f, raw)
        self.assertEqual(code, 0, out)
        self.assertEqual(raw.read_bytes(), bytes.fromhex(hexkey))
        if os.name == "posix":
            self.assertEqual(raw.stat().st_mode & 0o777, 0o600)
        self.assertNotIn(hexkey, out)
        self.assertEqual(run(BACKUP, "sse-c-raw", f, raw)[0], 3)  # never overwrites

    @unittest.skipUnless(os.name == "posix", "RLIMIT_FSIZE")
    def test_sse_c_raw_removed_when_write_fails(self):
        import resource, signal
        f = self.write("sse.key", secrets.token_hex(32))
        raw = self.tmp / "raw.bin"

        def limit():
            signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
            resource.setrlimit(resource.RLIMIT_FSIZE, (0, 0))

        p = subprocess.run(["php", str(BACKUP), "sse-c-raw", str(f), str(raw)], preexec_fn=limit, capture_output=True, text=True)
        self.assertEqual(p.returncode, 3, p.stdout + p.stderr)
        self.assertFalse(raw.exists(), "a failed write must not leave a raw key file")

    def test_platform_artifact_path_guard(self):
        key, ring = self.ring()
        fake = self.fake_checkout()
        fake_backup = fake / "scripts/key-custody/verify-backup-key.php"
        inside = fake / "a.enc"
        inside.write_bytes(b"x")
        self.assertEqual(run(fake_backup, "platform-artifact", ring, "k1", inside)[0], 3)  # inside the checkout
        work = self.tmp / "other-checkout"
        (work / ".git").mkdir(parents=True)
        (work / "a.enc").write_bytes(b"x")
        self.assertEqual(run(BACKUP, "platform-artifact", ring, "k1", work / "a.enc")[0], 3)  # inside any git work tree
        self.assertEqual(run(BACKUP, "platform-artifact", ring, "k1", "a.enc")[0], 3)  # relative
        (self.tmp / "sub").mkdir()
        (self.tmp / "a.enc").write_bytes(b"x")
        self.assertEqual(run(BACKUP, "platform-artifact", ring, "k1", f"{self.tmp}/sub/../a.enc")[0], 3)  # traversal
        # an outside artifact still reaches the format check (bad magic = 5), not the guard
        self.assertEqual(run(BACKUP, "platform-artifact", ring, "k1", self.tmp / "a.enc")[0], 5)

    # ---- path refusals (keys must be absolute and outside the repository/any git work tree)
    def fake_checkout(self):
        """A copy of the helper scripts in a throw-away tree, so refusals of the repository
        root can be tested without ever writing a file into the real working tree."""
        fake = self.tmp / "fake-repo"
        for rel in ("scripts/key-custody/verify-backup-key.php", "scripts/key-custody/verify-connector-key.php", "scripts/connector/keygen.php"):
            (fake / rel).parent.mkdir(parents=True, exist_ok=True)
            (fake / rel).write_bytes((ROOT / rel).read_bytes())
        return fake

    def test_paths_inside_repo_or_git_worktree_refused(self):
        hexkey = secrets.token_hex(32)
        outside = self.write("sse.key", hexkey)
        # the helper's own checkout (no .git here: only the script location identifies it)
        fake = self.fake_checkout()
        fake_backup = fake / "scripts/key-custody/verify-backup-key.php"
        fake_connector = fake / "scripts/key-custody/verify-connector-key.php"
        fake_keygen = fake / "scripts/connector/keygen.php"
        inside = fake / "sse.key"
        inside.write_text(hexkey)
        inside.chmod(0o600)
        self.assertEqual(run(fake_backup, "sse-c", inside)[0], 3)
        self.assertEqual(run(fake_backup, "sse-c-raw", outside, fake / "sse.raw")[0], 3)
        self.assertFalse((fake / "sse.raw").exists())
        self.assertEqual(run(fake_keygen, fake / "new.key")[0], 1)
        self.assertFalse((fake / "new.key").exists())
        self.assertEqual(run(fake_keygen, self.tmp / "ok.key")[0], 0)  # outside it still works
        # any directory with a .git entry counts, even outside this repository
        work = self.tmp / "other-checkout"
        work.mkdir()
        (work / ".git").mkdir()
        self.assertEqual(run(BACKUP, "sse-c-raw", outside, work / "sse.raw")[0], 3)
        self.assertFalse((work / "sse.raw").exists())
        copy = work / "sse.key"
        copy.write_text(hexkey)
        copy.chmod(0o600)
        self.assertEqual(run(BACKUP, "sse-c", copy)[0], 3)
        key, pins, _ = self.connector_fixture()
        in_work = work / "connector.key"
        in_work.write_bytes(key.read_bytes())
        in_work.chmod(0o600)
        self.assertEqual(run(CONNECTOR, in_work, "--pins", pins)[0], 3)
        self.assertEqual(run(fake_connector, in_work, "--pins", pins)[0], 3)
        self.assertEqual(run(KEYGEN, work / "new.key")[0], 1)
        self.assertFalse((work / "new.key").exists())

    # ---- the documented Linux recovery block (docs/OWNER_KEY_CUSTODY.md 6.L), executed with a stub 7z
    def recovery_block(self):
        doc = (ROOT / "docs/OWNER_KEY_CUSTODY.md").read_text()
        block = re.search(r"```bash\n(.*?)```", doc[doc.index("### 6.L"):], re.S).group(1)
        fake = self.fake_checkout()
        _, public = run(KEYGEN, self.tmp / "src-connector.key")
        pins = fake / "wordpress/wp-caregrid-connector/update-keys.json"
        pins.parent.mkdir(parents=True)
        pins.write_text(json.dumps({"keys": [public.strip()]}))
        fp = __import__("hashlib").sha256(base64.b64decode(public.strip())).hexdigest()
        off = self.tmp / "off"
        off.mkdir()
        bindir = self.tmp / "bin"
        bindir.mkdir()
        stub = bindir / "7z"  # "x -oDIR ARCHIVE": the archive is a directory standing in for the real one
        stub.write_text('#!/bin/bash\nout="${2#-o}"; cp -r "${3%.7z}"/. "$out"/\n')
        stub.chmod(0o755)
        return block, fake, off, bindir, fp

    def run_block(self, block, fake, off, bindir, fp, archive_dir, **sub):
        archive = self.tmp / (archive_dir.name + ".7z")
        archive.write_text("stub")
        text = block
        for name, value in {"OFF": off, "REPO": fake, "FP": fp, "ARCHIVE": archive, **sub}.items():
            text = re.sub(rf"^{name}=\S*", f"{name}={value}", text, flags=re.M)
        script = self.tmp / "block.sh"
        script.write_text(text)
        env = {**os.environ, "PATH": f"{bindir}:{os.environ['PATH']}"}
        cwd = self.tmp / "cwd"
        cwd.mkdir(exist_ok=True)
        p = subprocess.run(["bash", str(script)], cwd=cwd, env=env, capture_output=True, text=True)
        self.assertEqual(list(cwd.iterdir()), [], "nothing may be extracted into the current directory")
        return p.returncode, p.stdout + p.stderr

    @unittest.skipUnless(os.name == "posix", "bash recovery block")
    def test_linux_recovery_block_requires_the_keys(self):
        block, fake, off, bindir, fp = self.recovery_block()
        full = self.tmp / "full"
        full.mkdir()
        (full / "connector.key").write_bytes((self.tmp / "src-connector.key").read_bytes())
        (full / "sse-c.key").write_text(secrets.token_hex(32))
        (full / "platform-keyring.json").write_text(json.dumps({"k1": base64.b64encode(os.urandom(32)).decode()}))
        code, out = self.run_block(block, fake, off, bindir, fp, full)
        self.assertEqual(code, 0, out)
        self.assertIn("3 FORMAT checks passed", out)  # PROVIDER=no must not read as a full test
        # an archive without the keys (for example only the canary) must FAIL, not pass with zero checks
        canary = self.tmp / "canary"
        canary.mkdir()
        (canary / "canary.txt").write_text("x")
        code, out = self.run_block(block, fake, off, bindir, fp, canary)
        self.assertNotEqual(code, 0)
        self.assertNotIn("recovery test finished", out)
        # partial archive: connector key present, SSE-C key missing
        partial = self.tmp / "partial"
        shutil.copytree(full, partial)
        (partial / "sse-c.key").unlink()
        self.assertNotEqual(self.run_block(block, fake, off, bindir, fp, partial)[0], 0)
        # file-name overrides may not traverse out of the scratch folder
        code, out = self.run_block(block, fake, off, bindir, fp, full, CONNECTOR_FILE="../connector.key")
        self.assertNotEqual(code, 0)
        self.assertNotIn("recovery test finished", out)
        # wrong fingerprint
        self.assertEqual(self.run_block(block, fake, off, bindir, "0" * 64, full)[0], 5)
        # a scratch folder inside the repository is refused
        (fake / "x").mkdir()
        code, out = self.run_block(block, fake, fake / "x", bindir, fp, full)
        self.assertNotEqual(code, 0)
        self.assertEqual(list((fake / "x").iterdir()), [])


    def test_relative_paths_refused(self):
        hexkey = secrets.token_hex(32)
        f = self.write("sse.key", hexkey)
        p = subprocess.run(["php", str(BACKUP), "sse-c", "sse.key"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(p.returncode, 3)
        p = subprocess.run(["php", str(BACKUP), "sse-c-raw", str(f), "sse.raw"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(p.returncode, 3)
        self.assertFalse((self.tmp / "sse.raw").exists())
        p = subprocess.run(["php", str(KEYGEN), "rel.key"], cwd=self.tmp, capture_output=True, text=True)
        self.assertEqual(p.returncode, 1)

    @unittest.skipUnless(os.name == "posix", "POSIX permission semantics")
    def test_backup_helper_rejects_loose_permissions(self):
        loose = self.write("loose-sse.key", secrets.token_hex(32), 0o644)
        self.assertEqual(run(BACKUP, "sse-c", loose)[0], 3)
        key, ring = self.ring()
        ring.chmod(0o640)
        self.assertEqual(run(BACKUP, "keyring", ring, "k1")[0], 3)

    def ring(self, key_id="k1"):
        key = os.urandom(32)
        return key, self.write("ring.json", json.dumps({key_id: base64.b64encode(key).decode()}))

    def test_keyring(self):
        key, ring = self.ring()
        code, out = run(BACKUP, "keyring", ring, "k1")
        self.assertEqual(code, 0, out)
        self.assertNotIn(base64.b64encode(key).decode(), out)
        self.assertEqual(run(BACKUP, "keyring", ring, "k2")[0], 4)
        short = self.write("short.json", json.dumps({"k1": base64.b64encode(b"x" * 16).decode()}))
        self.assertEqual(run(BACKUP, "keyring", short, "k1")[0], 4)

    def test_platform_artifact_roundtrip(self):
        key, ring = self.ring()
        plain = self.write("plain.bin", "synthetic test object " * 150000)  # > 3 MiB: several frames
        artifact = self.tmp / "a.enc"
        enc = self.write("enc.php", ENCRYPT)
        self.assertEqual(run("-f", enc, "--", plain, artifact, base64.b64encode(key).decode())[0], 0)
        digest = __import__("hashlib").sha256(plain.read_bytes()).hexdigest()
        code, out = run(BACKUP, "platform-artifact", ring, "k1", artifact, "--expect-sha256", digest)
        self.assertEqual(code, 0, out)
        self.assertIn(digest, out)
        self.assertEqual(run(BACKUP, "platform-artifact", ring, "k1", artifact, "--expect-sha256", "0" * 64)[0], 5)
        # wrong key
        _, wrong = self.ring()
        self.assertEqual(run(BACKUP, "platform-artifact", wrong, "k1", artifact)[0], 5)
        # truncated / not an artifact
        data = artifact.read_bytes()
        cut = self.tmp / "cut.enc"
        cut.write_bytes(data[:-5])
        self.assertEqual(run(BACKUP, "platform-artifact", ring, "k1", cut)[0], 5)
        self.assertEqual(run(BACKUP, "platform-artifact", ring, "k1", plain)[0], 5)


if __name__ == "__main__":
    unittest.main()
