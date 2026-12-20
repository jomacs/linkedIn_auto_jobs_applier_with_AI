"""Exercise the real CLI without browser sessions or credentials."""
import subprocess
import sys
import unittest


def cli(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, "-X", "utf8", "main.py", *args],
                          capture_output=True, encoding="utf-8", timeout=45)


class EntryTests(unittest.TestCase):
    def test_offline_and_legacy_routes(self) -> None:
        for platform in ("jobsdb", "linkedin"):
            result = cli("--platform", platform, "--help")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertIn("--platform", result.stdout)
        self.assertIn("collect", cli("--help").stdout)
        self.assertIn("--history", cli("history", "--help").stdout)
        self.assertNotEqual(cli().returncode, 0)
