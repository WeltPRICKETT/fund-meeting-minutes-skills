#!/usr/bin/env python3
"""Persistent, local-only DOCX template registry for fund-minutes skills."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import platform
import re
import shutil
import sys
import tempfile
import unicodedata
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from xml.etree import ElementTree as ET


SCHEMA_VERSION = 1
SKILL_ID = Path(__file__).resolve().parents[1].name
W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
R_NS = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
NS = {"w": W_NS, "r": R_NS}


class TemplateStoreError(RuntimeError):
    pass


def now_iso() -> str:
    return datetime.now(timezone.utc).astimezone().isoformat(timespec="seconds")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def safe_slug(value: str) -> str:
    normalized = unicodedata.normalize("NFKC", value).strip().lower()
    normalized = re.sub(r"[^a-z0-9\u4e00-\u9fff_-]+", "-", normalized)
    normalized = re.sub(r"-+", "-", normalized).strip("-_")
    if not normalized:
        raise TemplateStoreError("模板名称无法生成安全ID，请使用至少一个中文、英文或数字字符。")
    return normalized[:80]


def default_store_root() -> Path:
    override = os.environ.get("FUND_MINUTES_TEMPLATE_HOME")
    if override:
        return Path(override).expanduser().resolve()

    system = platform.system()
    if system == "Darwin":
        return (Path.home() / "Library" / "Application Support" / "fund-meeting-minutes-skills").resolve()
    if system == "Windows":
        base = Path(os.environ.get("APPDATA", str(Path.home() / "AppData" / "Roaming")))
        return (base / "fund-meeting-minutes-skills").resolve()
    base = Path(os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share")))
    return (base / "fund-meeting-minutes-skills").resolve()


def store_paths(root: Path) -> tuple[Path, Path, Path]:
    skill_root = root / SKILL_ID
    return skill_root, skill_root / "registry.json", skill_root / "templates"


def atomic_write_json(path: Path, payload: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{path.name}.", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(temp_name, path)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise


def load_registry(registry_path: Path) -> dict[str, Any]:
    if not registry_path.exists():
        return {
            "schema_version": SCHEMA_VERSION,
            "skill_id": SKILL_ID,
            "active_template_id": None,
            "templates": {},
        }
    try:
        payload = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise TemplateStoreError(f"模板注册表损坏：{registry_path}（{exc}）") from exc
    if payload.get("schema_version") != SCHEMA_VERSION or payload.get("skill_id") != SKILL_ID:
        raise TemplateStoreError(f"模板注册表与当前Skill不兼容：{registry_path}")
    payload.setdefault("active_template_id", None)
    payload.setdefault("templates", {})
    return payload


def read_part(archive: zipfile.ZipFile, name: str) -> bytes | None:
    try:
        return archive.read(name)
    except KeyError:
        return None


def text_of(paragraph: ET.Element) -> str:
    return "".join(node.text or "" for node in paragraph.findall(".//w:t", NS)).strip()


def paragraph_style_id(paragraph: ET.Element) -> str | None:
    style = paragraph.find("./w:pPr/w:pStyle", NS)
    return style.get(f"{{{W_NS}}}val") if style is not None else None


def parse_styles(styles_xml: bytes) -> dict[str, dict[str, Any]]:
    root = ET.fromstring(styles_xml)
    styles: dict[str, dict[str, Any]] = {}
    for style in root.findall(".//w:style", NS):
        style_id = style.get(f"{{{W_NS}}}styleId")
        if not style_id:
            continue
        name_node = style.find("./w:name", NS)
        outline = style.find("./w:pPr/w:outlineLvl", NS)
        styles[style_id] = {
            "name": name_node.get(f"{{{W_NS}}}val") if name_node is not None else style_id,
            "outline_level": int(outline.get(f"{{{W_NS}}}val")) if outline is not None else None,
        }
    return styles


def heading_level(style_id: str | None, style: dict[str, Any] | None) -> int | None:
    if not style_id:
        return None
    style_name = (style or {}).get("name", style_id)
    outline = (style or {}).get("outline_level")
    if isinstance(outline, int) and 0 <= outline <= 8:
        return outline + 1
    combined = f"{style_id} {style_name}".lower().replace(" ", "")
    match = re.search(r"(?:heading|标题)([1-9])", combined)
    if match:
        return int(match.group(1))
    return None


def inspect_docx(path: Path, explicit_headings: list[str] | None = None) -> dict[str, Any]:
    if path.suffix.lower() != ".docx":
        raise TemplateStoreError("目前只支持Word DOCX模板；请先把其他格式另存为.docx。")
    if not path.is_file():
        raise TemplateStoreError(f"模板不存在：{path}")

    required = {"[Content_Types].xml", "word/document.xml", "word/styles.xml"}
    try:
        with zipfile.ZipFile(path) as archive:
            bad_member = archive.testzip()
            if bad_member:
                raise TemplateStoreError(f"DOCX压缩包损坏，首个坏文件：{bad_member}")
            names = set(archive.namelist())
            missing = sorted(required - names)
            if missing:
                raise TemplateStoreError(f"DOCX缺少必要OOXML部件：{', '.join(missing)}")

            document_xml = archive.read("word/document.xml")
            styles_xml = archive.read("word/styles.xml")
            styles = parse_styles(styles_xml)
            document_root = ET.fromstring(document_xml)

            detected_headings: list[dict[str, Any]] = []
            title_candidates: list[dict[str, Any]] = []
            all_text: list[str] = []
            for index, paragraph in enumerate(document_root.findall(".//w:body//w:p", NS), start=1):
                text = text_of(paragraph)
                if not text:
                    continue
                all_text.append(text)
                style_id = paragraph_style_id(paragraph)
                style = styles.get(style_id or "")
                level = heading_level(style_id, style)
                style_name = (style or {}).get("name", style_id)
                if level is not None:
                    detected_headings.append(
                        {"text": text, "level": level, "style_id": style_id, "style_name": style_name, "order": index}
                    )
                if str(style_name).lower() in {"title", "标题"} or str(style_id).lower() == "title":
                    title_candidates.append({"text": text, "style_id": style_id, "order": index})

            if explicit_headings is not None:
                positions: dict[str, list[int]] = {}
                for index, value in enumerate(all_text, start=1):
                    positions.setdefault(value, []).append(index)
                missing_explicit = [value for value in explicit_headings if value not in positions]
                if missing_explicit:
                    raise TemplateStoreError(f"指定标题未在模板中找到：{', '.join(missing_explicit)}")
                heading_contract = [
                    {"text": value, "level": None, "style_id": None, "style_name": None, "order": positions[value][0]}
                    for value in explicit_headings
                ]
                heading_source = "user"
            else:
                heading_contract = detected_headings
                heading_source = "auto"

            protected_parts: dict[str, str] = {}
            protected_prefixes = (
                "word/header",
                "word/footer",
                "word/theme/",
            )
            protected_names = {"word/styles.xml", "word/numbering.xml", "word/settings.xml", "word/fontTable.xml"}
            for name in sorted(names):
                if name in protected_names or name.startswith(protected_prefixes):
                    protected_parts[name] = sha256_bytes(archive.read(name))

            sections = document_root.findall(".//w:sectPr", NS)
            drawings = document_root.findall(".//w:drawing", NS) + document_root.findall(".//w:pict", NS)
            text_boxes = document_root.findall(".//w:txbxContent", NS)
            relationships = read_part(archive, "word/_rels/document.xml.rels")

            return {
                "template_sha256": sha256_file(path),
                "template_size_bytes": path.stat().st_size,
                "heading_contract": heading_contract,
                "heading_source": heading_source,
                "profile_status": "ready" if heading_contract else "needs_configuration",
                "title_candidates": title_candidates,
                "structure": {
                    "section_count": len(sections),
                    "drawing_count": len(drawings),
                    "text_box_count": len(text_boxes),
                    "relationship_count": relationships.count(b"<Relationship") if relationships else 0,
                    "protected_part_sha256": protected_parts,
                },
            }
    except zipfile.BadZipFile as exc:
        raise TemplateStoreError(f"文件不是有效DOCX：{path}") from exc
    except ET.ParseError as exc:
        raise TemplateStoreError(f"DOCX XML无法解析：{path}（{exc}）") from exc


def get_record(registry: dict[str, Any], identifier: str | None) -> tuple[str, dict[str, Any]]:
    template_id = identifier or registry.get("active_template_id")
    if not template_id:
        raise TemplateStoreError(
            f"{SKILL_ID}尚未导入并激活模板。请先运行：python3 scripts/template_store.py import --template /path/to/template.docx --name my-template --activate"
        )
    record = registry.get("templates", {}).get(template_id)
    if not record:
        raise TemplateStoreError(f"模板ID不存在：{template_id}")
    return template_id, record


def verify_record(record: dict[str, Any]) -> Path:
    stored = Path(record["stored_path"])
    if not stored.is_file():
        raise TemplateStoreError(f"已注册模板文件丢失：{stored}")
    current = sha256_file(stored)
    if current != record.get("template_sha256"):
        raise TemplateStoreError(f"已注册模板哈希变化，拒绝继续：{stored}")
    inspect_docx(stored, [item["text"] for item in record.get("heading_contract", [])] or None)
    if record.get("profile_status") != "ready":
        raise TemplateStoreError(
            "模板已导入，但未确定需要保留的小标题。请运行configure并逐个传入--heading，或在确认模板确实没有固定小标题时使用--allow-no-headings。"
        )
    return stored


def command_import(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    source = Path(args.template).expanduser().resolve()
    explicit = list(args.heading) if args.heading else None
    inspection = inspect_docx(source, explicit)
    template_id = safe_slug(args.name)
    skill_root, registry_path, templates_dir = store_paths(root)
    registry = load_registry(registry_path)
    if template_id in registry["templates"] and not args.replace:
        raise TemplateStoreError(f"模板ID已存在：{template_id}。如需替换，请显式加入--replace。")

    templates_dir.mkdir(parents=True, exist_ok=True)
    target = templates_dir / f"{template_id}.docx"
    fd, temp_name = tempfile.mkstemp(prefix=f".{template_id}.", suffix=".docx", dir=str(templates_dir))
    os.close(fd)
    try:
        shutil.copy2(source, temp_name)
        if sha256_file(Path(temp_name)) != inspection["template_sha256"]:
            raise TemplateStoreError("模板复制后的SHA-256不一致，导入已中止。")
        os.replace(temp_name, target)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise

    record = {
        "template_id": template_id,
        "name": args.name,
        "source_filename": source.name,
        "stored_path": str(target),
        "imported_at": now_iso(),
        **inspection,
    }
    registry["templates"][template_id] = record
    if args.activate:
        registry["active_template_id"] = template_id
    atomic_write_json(registry_path, registry)
    return {
        "status": "imported",
        "skill_id": SKILL_ID,
        "store_root": str(skill_root),
        "registry_path": str(registry_path),
        "active": registry["active_template_id"] == template_id,
        **record,
    }


def command_configure(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    _, registry_path, _ = store_paths(root)
    registry = load_registry(registry_path)
    template_id, record = get_record(registry, args.name)
    headings = list(args.heading or [])
    if not headings and not args.allow_no_headings:
        raise TemplateStoreError("请至少传入一个--heading；若模板确实没有固定小标题，请显式使用--allow-no-headings。")
    stored = Path(record["stored_path"])
    inspection = inspect_docx(stored, headings if headings else None)
    record["heading_contract"] = inspection["heading_contract"] if headings else []
    record["heading_source"] = "user_no_headings" if not headings else "user"
    record["profile_status"] = "ready"
    record["configured_at"] = now_iso()
    registry["templates"][template_id] = record
    atomic_write_json(registry_path, registry)
    return {"status": "configured", "template_id": template_id, **record}


def command_activate(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    _, registry_path, _ = store_paths(root)
    registry = load_registry(registry_path)
    template_id, record = get_record(registry, args.name)
    verify_record(record)
    registry["active_template_id"] = template_id
    atomic_write_json(registry_path, registry)
    return {"status": "activated", "template_id": template_id, "name": record["name"]}


def command_list(_args: argparse.Namespace, root: Path) -> dict[str, Any]:
    skill_root, registry_path, _ = store_paths(root)
    registry = load_registry(registry_path)
    return {
        "status": "ok",
        "skill_id": SKILL_ID,
        "store_root": str(skill_root),
        "registry_path": str(registry_path),
        "active_template_id": registry.get("active_template_id"),
        "templates": list(registry.get("templates", {}).values()),
    }


def command_resolve(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    _, registry_path, _ = store_paths(root)
    registry = load_registry(registry_path)
    template_id, record = get_record(registry, args.name)
    stored = verify_record(record)
    return {
        "status": "ready",
        "skill_id": SKILL_ID,
        "template_id": template_id,
        "name": record["name"],
        "template_path": str(stored),
        "template_sha256": record["template_sha256"],
        "heading_contract": record.get("heading_contract", []),
        "structure": record.get("structure", {}),
    }


def command_copy(args: argparse.Namespace, root: Path) -> dict[str, Any]:
    resolved = command_resolve(args, root)
    source = Path(resolved["template_path"])
    output = Path(args.output).expanduser().resolve()
    if output.exists():
        raise TemplateStoreError(f"输出文件已存在，拒绝覆盖：{output}")
    output.parent.mkdir(parents=True, exist_ok=True)
    fd, temp_name = tempfile.mkstemp(prefix=f".{output.stem}.", suffix=output.suffix, dir=str(output.parent))
    os.close(fd)
    try:
        shutil.copy2(source, temp_name)
        copied_sha = sha256_file(Path(temp_name))
        if copied_sha != resolved["template_sha256"]:
            raise TemplateStoreError("工作副本SHA-256与注册模板不一致。")
        os.replace(temp_name, output)
    except Exception:
        try:
            os.unlink(temp_name)
        except FileNotFoundError:
            pass
        raise

    receipt = {
        "schema_version": 1,
        "created_at": now_iso(),
        "skill_id": SKILL_ID,
        "template_id": resolved["template_id"],
        "template_path": resolved["template_path"],
        "template_sha256": resolved["template_sha256"],
        "working_copy_path": str(output),
        "working_copy_initial_sha256": sha256_file(output),
        "heading_contract": resolved["heading_contract"],
        "structure": resolved["structure"],
    }
    if args.receipt:
        atomic_write_json(Path(args.receipt).expanduser().resolve(), receipt)
    return {"status": "copied", **receipt}


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description=f"{SKILL_ID}本地DOCX模板注册器")
    parser.add_argument("--store-root", help="覆盖本地模板数据根目录；也可使用FUND_MINUTES_TEMPLATE_HOME。")
    subparsers = parser.add_subparsers(dest="command", required=True)

    import_parser = subparsers.add_parser("import", help="导入模板到本机持久目录。")
    import_parser.add_argument("--template", required=True)
    import_parser.add_argument("--name", required=True)
    import_parser.add_argument("--heading", action="append", help="重复传入，显式固定模板小标题及顺序。")
    import_parser.add_argument("--activate", action="store_true")
    import_parser.add_argument("--replace", action="store_true")

    configure_parser = subparsers.add_parser("configure", help="设置已导入模板的小标题契约。")
    configure_parser.add_argument("--name", help="模板ID；省略时使用当前激活模板。")
    configure_parser.add_argument("--heading", action="append")
    configure_parser.add_argument("--allow-no-headings", action="store_true")

    activate_parser = subparsers.add_parser("activate", help="激活一个已导入模板。")
    activate_parser.add_argument("--name", required=True)

    subparsers.add_parser("list", help="列出本机模板；只输出本地注册表信息。")

    resolve_parser = subparsers.add_parser("resolve", help="解析并验证当前模板。")
    resolve_parser.add_argument("--name")

    inspect_parser = subparsers.add_parser("inspect", help="解析并验证当前模板。")
    inspect_parser.add_argument("--name")

    copy_parser = subparsers.add_parser("copy", help="从激活模板创建不可覆盖的工作副本。")
    copy_parser.add_argument("--name")
    copy_parser.add_argument("--output", required=True)
    copy_parser.add_argument("--receipt")

    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    root = Path(args.store_root).expanduser().resolve() if args.store_root else default_store_root()
    try:
        if args.command == "import":
            result = command_import(args, root)
        elif args.command == "configure":
            result = command_configure(args, root)
        elif args.command == "activate":
            result = command_activate(args, root)
        elif args.command == "list":
            result = command_list(args, root)
        elif args.command in {"resolve", "inspect"}:
            result = command_resolve(args, root)
        elif args.command == "copy":
            result = command_copy(args, root)
        else:
            parser.error(f"未知命令：{args.command}")
            return 2
    except TemplateStoreError as exc:
        print(json.dumps({"status": "error", "skill_id": SKILL_ID, "error": str(exc)}, ensure_ascii=False, indent=2), file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
