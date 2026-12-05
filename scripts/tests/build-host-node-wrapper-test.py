#!/usr/bin/env python3
"""The no-AVX2 node wrapper: fixed absolute interpreters, no caller-controlled choice."""
import os, re, stat, subprocess, tempfile, unittest
from pathlib import Path

W = Path(__file__).resolve().parents[2] / "deploy/build-host/wpcaregrid-node"


class Wrapper(unittest.TestCase):
    def run_with(self, cpuinfo):
        with tempfile.TemporaryDirectory() as d:
            info = Path(d, "cpuinfo"); info.write_text(cpuinfo)
            node = Path(d, "node"); node.write_text("#!/bin/sh\necho NATIVE $*\n"); node.chmod(0o755)
            qemu = Path(d, "qemu"); qemu.write_text("#!/bin/sh\necho EMULATED $*\n"); qemu.chmod(0o755)
            text = W.read_text().replace("/proc/cpuinfo", str(info)).replace(
                "/usr/bin/qemu-x86_64", str(qemu)).replace("/usr/bin/node", str(node))
            script = Path(d, "w"); script.write_text(text); script.chmod(0o755)
            self.node_path = str(node)
            return subprocess.run([str(script), "--version"], capture_output=True, text=True,
                                  env={"PATH": "/usr/bin:/bin"}).stdout.strip()

    def test_avx2_cpu_runs_native(self):
        self.assertEqual(self.run_with("flags : fpu sse4_2 avx avx2\n"), "NATIVE --version")

    def test_cpu_without_avx2_is_emulated(self):
        self.assertEqual(self.run_with("flags : fpu sse4_2 avx\n"), "EMULATED -cpu max /usr/bin/node --version".replace("/usr/bin/node", self.node_path))
        self.assertTrue(self.run_with("flags : fpu sse4_2\n").startswith("EMULATED -cpu max"))

    def test_only_fixed_absolute_paths(self):
        text = W.read_text()
        execs = re.findall(r"^\s*exec (\S+)", text, re.M)
        self.assertEqual(execs, ["/usr/bin/node", "/usr/bin/qemu-x86_64"])
        self.assertTrue(stat.S_IMODE(W.stat().st_mode) == 0o755)
        subprocess.run(["sh", "-n", str(W)], check=True)


if __name__ == "__main__":
    unittest.main()
