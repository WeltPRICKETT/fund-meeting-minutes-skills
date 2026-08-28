from __future__ import annotations

import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "scripts" / "install.sh"


class InstallTests(unittest.TestCase):
    def test_installs_both_skills(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "skills"
            result = subprocess.run(
                [str(INSTALL), "--target", str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
            self.assertTrue((target / "private-fund-minutes" / "SKILL.md").is_file())
            self.assertTrue((target / "public-fund-minutes" / "SKILL.md").is_file())

    def test_preflight_prevents_partial_install(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "skills"
            (target / "public-fund-minutes").mkdir(parents=True)
            result = subprocess.run(
                [str(INSTALL), "--target", str(target)],
                capture_output=True,
                text=True,
            )
            self.assertEqual(result.returncode, 2)
            self.assertFalse((target / "private-fund-minutes").exists())


if __name__ == "__main__":
    unittest.main()
