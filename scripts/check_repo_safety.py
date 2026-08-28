#!/usr/bin/env python3
"""Fail closed when private templates, source materials, or secrets enter the repo."""

from __future__ import annotations

import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
SKILLS = ("private-fund-minutes", "public-fund-minutes")
IGNORED_DIRS = {".git", "dist", ".eval-workspaces", ".eval-fixtures", "__pycache__", ".venv", "venv"}
BLOCKED_EXTENSIONS = {
    ".docx",
    ".docm",
    ".dotx",
    ".dotm",
    ".ppt",
    ".pptx",
    ".pdf",
    ".xls",
    ".xlsx",
    ".csv",
    ".mp3",
    ".mp4",
    ".mov",
    ".m4a",
    ".wav",
    ".aac",
    ".flac",
    ".png",
    ".jpg",
    ".jpeg",
    ".webp",
    ".tiff",
    ".bmp",
    ".pem",
    ".key",
    ".p12",
    ".pfx",
}
BLOCKED_NAMES = {"registry.json", "template_copy.json", ".env"}
SECRET_PATTERNS = {
    "GitHub token": re.compile(r"\bgh[oprsu]_[A-Za-z0-9_]{20,}\b"),
    "OpenAI token": re.compile(r"\bsk-[A-Za-z0-9_-]{20,}\b"),
    "AWS access key": re.compile(r"\bAKIA[0-9A-Z]{16}\b"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
PRIVATE_PATH_PATTERNS = (
    re.compile(r"/Users/[^/]+/(?:project|Documents)/Work/"),
    re.compile(r"[A-Za-z]:\\Users\\[^\\]+\\(?:Documents|Desktop)\\"),
)
MAX_SOURCE_BYTES = 1_000_000


def repository_files() -> list[Path]:
    try:
        result = subprocess.run(
            ["git", "-C", str(PROJECT_ROOT), "ls-files", "-co", "--exclude-standard"],
            check=True,
            capture_output=True,
            text=True,
        )
        paths = [PROJECT_ROOT / line for line in result.stdout.splitlines() if line]
        if paths:
            return sorted(path for path in paths if path.is_file())
    except (subprocess.CalledProcessError, FileNotFoundError):
        pass
    return sorted(
        path
        for path in PROJECT_ROOT.rglob("*")
        if path.is_file() and not any(part in IGNORED_DIRS for part in path.relative_to(PROJECT_ROOT).parts)
    )


def inspect_skill_archive(path: Path) -> list[str]:
    findings: list[str] = []
    try:
        with zipfile.ZipFile(path) as archive:
            for name in archive.namelist():
                suffix = Path(name).suffix.lower()
                if suffix in BLOCKED_EXTENSIONS:
                    findings.append(f"release archive contains blocked material: {path.name}:{name}")
                if Path(name).name in BLOCKED_NAMES:
                    findings.append(f"release archive contains local registry data: {path.name}:{name}")
    except zipfile.BadZipFile:
        findings.append(f"invalid .skill archive: {path}")
    return findings


def main() -> int:
    findings: list[str] = []
    scanned = repository_files()

    for skill_name in SKILLS:
        skill_root = PROJECT_ROOT / "skills" / skill_name
        for required in ("SKILL.md", "scripts/template_store.py", "scripts/validate_minutes.py"):
            if not (skill_root / required).is_file():
                findings.append(f"missing required skill file: skills/{skill_name}/{required}")

    for path in scanned:
        relative = path.relative_to(PROJECT_ROOT)
        if any(part in IGNORED_DIRS for part in relative.parts):
            continue
        suffix = path.suffix.lower()
        if suffix in BLOCKED_EXTENSIONS:
            findings.append(f"blocked business/template extension: {relative}")
            continue
        if path.name in BLOCKED_NAMES or path.name.startswith(".env."):
            findings.append(f"blocked local registry/secret filename: {relative}")
            continue
        if path.stat().st_size > MAX_SOURCE_BYTES:
            findings.append(f"unexpectedly large source file ({path.stat().st_size} bytes): {relative}")
            continue
        try:
            text = path.read_text(encoding="utf-8")
        except UnicodeDecodeError:
            findings.append(f"unexpected binary file: {relative}")
            continue
        for label, pattern in SECRET_PATTERNS.items():
            if pattern.search(text):
                findings.append(f"possible {label}: {relative}")
        for pattern in PRIVATE_PATH_PATTERNS:
            if pattern.search(text):
                findings.append(f"private absolute workspace path: {relative}")

    dist_dir = PROJECT_ROOT / "dist"
    if dist_dir.is_dir():
        for archive in dist_dir.glob("*.skill"):
            findings.extend(inspect_skill_archive(archive))

    result = {
        "status": "fail" if findings else "pass",
        "project_root": str(PROJECT_ROOT),
        "scanned_files": len(scanned),
        "findings": findings,
        "guarantees": {
            "docx_templates_in_repo": False if not findings else None,
            "business_media_in_repo": False if not findings else None,
            "local_template_registry_in_repo": False if not findings else None,
        },
    }
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 1 if findings else 0


if __name__ == "__main__":
    raise SystemExit(main())
