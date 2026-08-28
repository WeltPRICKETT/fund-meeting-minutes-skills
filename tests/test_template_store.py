from __future__ import annotations

import hashlib
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from docx_factory import make_docx


ROOT = Path(__file__).resolve().parents[1]
PRIVATE_SCRIPT = ROOT / "skills" / "private-fund-minutes" / "scripts" / "template_store.py"
PUBLIC_SCRIPT = ROOT / "skills" / "public-fund-minutes" / "scripts" / "template_store.py"


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def run(script: Path, store: Path, *args: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, str(script), "--store-root", str(store), *args],
        capture_output=True,
        text=True,
    )


class TemplateStoreTests(unittest.TestCase):
    def test_missing_template_refuses_generation(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            result = run(PRIVATE_SCRIPT, Path(temp) / "store", "resolve")
            self.assertEqual(result.returncode, 2)
            self.assertIn("尚未导入并激活模板", result.stderr)

    def test_import_persists_activates_and_copies_without_mutating_source(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = make_docx(root / "source.docx", ["管理人简介", "公司介绍", "Q&A"])
            source_hash = sha256(source)
            store = root / "store"
            imported = run(
                PRIVATE_SCRIPT,
                store,
                "import",
                "--template",
                str(source),
                "--name",
                "虚构私募模板",
                "--activate",
            )
            self.assertEqual(imported.returncode, 0, imported.stderr)
            payload = json.loads(imported.stdout)
            self.assertEqual(payload["profile_status"], "ready")
            self.assertTrue(payload["active"])
            self.assertNotEqual(Path(payload["stored_path"]).parent, ROOT)
            self.assertEqual(source_hash, sha256(source))

            output = root / "output.docx"
            receipt = root / "receipt.json"
            copied = run(
                PRIVATE_SCRIPT,
                store,
                "copy",
                "--output",
                str(output),
                "--receipt",
                str(receipt),
            )
            self.assertEqual(copied.returncode, 0, copied.stderr)
            self.assertEqual(source_hash, sha256(output))
            self.assertTrue(receipt.is_file())

            duplicate = run(PRIVATE_SCRIPT, store, "copy", "--output", str(output))
            self.assertEqual(duplicate.returncode, 2)
            self.assertIn("拒绝覆盖", duplicate.stderr)

    def test_private_and_public_registries_are_isolated(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            store = root / "store"
            private_source = make_docx(root / "private.docx", ["管理人简介", "Q&A"])
            public_source = make_docx(root / "public.docx", ["投资框架", "Q&A"])
            self.assertEqual(
                run(PRIVATE_SCRIPT, store, "import", "--template", str(private_source), "--name", "private", "--activate").returncode,
                0,
            )
            unresolved_public = run(PUBLIC_SCRIPT, store, "resolve")
            self.assertEqual(unresolved_public.returncode, 2)
            self.assertEqual(
                run(PUBLIC_SCRIPT, store, "import", "--template", str(public_source), "--name", "public", "--activate").returncode,
                0,
            )
            private_payload = json.loads(run(PRIVATE_SCRIPT, store, "resolve").stdout)
            public_payload = json.loads(run(PUBLIC_SCRIPT, store, "resolve").stdout)
            self.assertNotEqual(private_payload["template_path"], public_payload["template_path"])

    def test_hash_tampering_is_detected(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = make_docx(root / "source.docx", ["Q&A"])
            store = root / "store"
            imported = run(PRIVATE_SCRIPT, store, "import", "--template", str(source), "--name", "tamper", "--activate")
            payload = json.loads(imported.stdout)
            Path(payload["stored_path"]).write_bytes(b"tampered")
            resolved = run(PRIVATE_SCRIPT, store, "resolve")
            self.assertEqual(resolved.returncode, 2)
            self.assertIn("哈希变化", resolved.stderr)

    def test_headingless_template_requires_explicit_configuration(self) -> None:
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            source = make_docx(root / "source.docx", [], ["无固定标题的虚构模板"])
            store = root / "store"
            imported = run(PRIVATE_SCRIPT, store, "import", "--template", str(source), "--name", "plain", "--activate")
            self.assertEqual(imported.returncode, 0, imported.stderr)
            self.assertEqual(json.loads(imported.stdout)["profile_status"], "needs_configuration")
            self.assertEqual(run(PRIVATE_SCRIPT, store, "resolve").returncode, 2)
            configured = run(PRIVATE_SCRIPT, store, "configure", "--allow-no-headings")
            self.assertEqual(configured.returncode, 0, configured.stderr)
            self.assertEqual(run(PRIVATE_SCRIPT, store, "resolve").returncode, 0)


if __name__ == "__main__":
    unittest.main()
