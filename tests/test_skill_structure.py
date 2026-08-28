from __future__ import annotations

import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("private-fund-minutes", "public-fund-minutes")


class SkillStructureTests(unittest.TestCase):
    def test_skill_frontmatter_and_resources(self) -> None:
        for skill_name in SKILLS:
            with self.subTest(skill=skill_name):
                root = ROOT / "skills" / skill_name
                skill_md = root / "SKILL.md"
                text = skill_md.read_text(encoding="utf-8")
                self.assertTrue(text.startswith("---\n"))
                frontmatter = text.split("---", 2)[1]
                self.assertRegex(frontmatter, rf"(?m)^name:\s*{re.escape(skill_name)}$")
                self.assertRegex(frontmatter, r"(?m)^description:\s*.+$")
                self.assertLessEqual(len(text.splitlines()), 500)
                self.assertTrue((root / "scripts" / "template_store.py").is_file())
                self.assertTrue((root / "scripts" / "validate_minutes.py").is_file())
                self.assertTrue((root / "references" / "template-lifecycle.md").is_file())
                self.assertTrue((root / "references" / "source-fidelity.md").is_file())
                self.assertTrue((root / "references" / "validation.md").is_file())
                self.assertTrue((root / "evals" / "evals.json").is_file())

    def test_skills_are_independent(self) -> None:
        private_text = (ROOT / "skills" / "private-fund-minutes" / "SKILL.md").read_text(encoding="utf-8")
        public_text = (ROOT / "skills" / "public-fund-minutes" / "SKILL.md").read_text(encoding="utf-8")
        self.assertNotIn("../public-fund-minutes", private_text)
        self.assertNotIn("../private-fund-minutes", public_text)


if __name__ == "__main__":
    unittest.main()
