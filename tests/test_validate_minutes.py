from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

from docx_factory import make_docx


ROOT = Path(__file__).resolve().parents[1]
SKILL_ROOT = ROOT / "skills" / "private-fund-minutes"
STORE_SCRIPT = SKILL_ROOT / "scripts" / "template_store.py"
VALIDATE_SCRIPT = SKILL_ROOT / "scripts" / "validate_minutes.py"


def run(*args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run([sys.executable, *args], capture_output=True, text=True)


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


class ValidateMinutesTests(unittest.TestCase):
    def test_fully_bound_structural_validation_passes(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = make_docx(root / "template.docx", ["投资框架", "市场观点", "Q&A"])
            store = root / "store"
            imported = run(
                str(STORE_SCRIPT),
                "--store-root",
                str(store),
                "import",
                "--template",
                str(template),
                "--name",
                "test",
                "--activate",
            )
            self.assertEqual(imported.returncode, 0, imported.stderr)
            output = root / "output.docx"
            receipt = root / "receipt.json"
            copied = run(
                str(STORE_SCRIPT),
                "--store-root",
                str(store),
                "copy",
                "--output",
                str(output),
                "--receipt",
                str(receipt),
            )
            self.assertEqual(copied.returncode, 0, copied.stderr)
            output_sha = sha256(output)
            semantic = root / "semantic.json"
            coverage = root / "coverage.json"
            render = root / "render.json"
            semantic.write_text(json.dumps({"final_status": "pass", "docx_sha256": output_sha, "issues": []}), encoding="utf-8")
            coverage.write_text(json.dumps({"final_status": "pass", "docx_sha256": output_sha, "issues": []}), encoding="utf-8")
            render.write_text(json.dumps({"status": "rendered", "docx_sha256": output_sha, "issues": []}), encoding="utf-8")
            validated = run(
                str(VALIDATE_SCRIPT),
                "--docx",
                str(output),
                "--template-receipt",
                str(receipt),
                "--semantic-audit",
                str(semantic),
                "--content-coverage",
                str(coverage),
                "--render-manifest",
                str(render),
            )
            self.assertEqual(validated.returncode, 0, validated.stdout + validated.stderr)
            self.assertEqual(json.loads(validated.stdout)["final_status"], "pass")

    def test_missing_template_heading_fails(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = make_docx(root / "template.docx", ["管理人简介", "Q&A"])
            store = root / "store"
            imported = run(
                str(STORE_SCRIPT),
                "--store-root",
                str(store),
                "import",
                "--template",
                str(template),
                "--name",
                "test",
                "--activate",
            )
            self.assertEqual(imported.returncode, 0, imported.stderr)
            output = root / "output.docx"
            receipt = root / "receipt.json"
            self.assertEqual(
                run(
                    str(STORE_SCRIPT),
                    "--store-root",
                    str(store),
                    "copy",
                    "--output",
                    str(output),
                    "--receipt",
                    str(receipt),
                ).returncode,
                0,
            )
            with zipfile.ZipFile(output, "r") as source:
                members = {name: source.read(name) for name in source.namelist()}
            members["word/document.xml"] = members["word/document.xml"].replace("管理人简介".encode(), "错误标题".encode())
            with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED) as target:
                for name, data in members.items():
                    target.writestr(name, data)
            validated = run(
                str(VALIDATE_SCRIPT),
                "--docx",
                str(output),
                "--template-receipt",
                str(receipt),
            )
            self.assertEqual(validated.returncode, 1)
            payload = json.loads(validated.stdout)
            self.assertEqual(payload["final_status"], "fail")
            self.assertTrue(any("管理人简介" in item for item in payload["errors"]))

    def test_missing_audit_bindings_is_only_partial(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = make_docx(root / "template.docx", ["投资框架", "Q&A"])
            store = root / "store"
            self.assertEqual(
                run(
                    str(STORE_SCRIPT),
                    "--store-root",
                    str(store),
                    "import",
                    "--template",
                    str(template),
                    "--name",
                    "test",
                    "--activate",
                ).returncode,
                0,
            )
            output = root / "output.docx"
            receipt = root / "receipt.json"
            self.assertEqual(
                run(
                    str(STORE_SCRIPT),
                    "--store-root",
                    str(store),
                    "copy",
                    "--output",
                    str(output),
                    "--receipt",
                    str(receipt),
                ).returncode,
                0,
            )
            validated = run(
                str(VALIDATE_SCRIPT),
                "--docx",
                str(output),
                "--template-receipt",
                str(receipt),
            )
            self.assertEqual(validated.returncode, 2)
            payload = json.loads(validated.stdout)
            self.assertEqual(payload["final_status"], "partial")
            self.assertTrue(any("内容覆盖审计" in item for item in payload["warnings"]))

    def test_unbound_audit_cannot_produce_pass(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            template = make_docx(root / "template.docx", ["投资框架", "Q&A"])
            store = root / "store"
            self.assertEqual(
                run(
                    str(STORE_SCRIPT),
                    "--store-root",
                    str(store),
                    "import",
                    "--template",
                    str(template),
                    "--name",
                    "test",
                    "--activate",
                ).returncode,
                0,
            )
            output = root / "output.docx"
            receipt = root / "receipt.json"
            self.assertEqual(
                run(
                    str(STORE_SCRIPT),
                    "--store-root",
                    str(store),
                    "copy",
                    "--output",
                    str(output),
                    "--receipt",
                    str(receipt),
                ).returncode,
                0,
            )
            unbound = root / "unbound.json"
            unbound.write_text(json.dumps({"issues": []}), encoding="utf-8")
            validated = run(
                str(VALIDATE_SCRIPT),
                "--docx",
                str(output),
                "--template-receipt",
                str(receipt),
                "--semantic-audit",
                str(unbound),
                "--content-coverage",
                str(unbound),
                "--render-manifest",
                str(unbound),
            )
            self.assertEqual(validated.returncode, 2)
            payload = json.loads(validated.stdout)
            self.assertEqual(payload["final_status"], "partial")
            self.assertTrue(any("没有DOCX SHA绑定字段" in item for item in payload["warnings"]))
            self.assertTrue(any("没有明确审计状态" in item for item in payload["warnings"]))


if __name__ == "__main__":
    unittest.main()
