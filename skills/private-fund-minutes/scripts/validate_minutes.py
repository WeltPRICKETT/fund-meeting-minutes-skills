#!/usr/bin/env python3
"""Validate a generated minutes DOCX against its imported-template receipt."""

from __future__ import annotations

import argparse
import json
import re
import sys
import zipfile
from pathlib import Path, PurePosixPath
from typing import Any
from xml.etree import ElementTree as ET

import template_store


W_NS = template_store.W_NS
NS = template_store.NS
REL_NS = "http://schemas.openxmlformats.org/package/2006/relationships"
FORBIDDEN_BODY_MARKERS = (
    "待确认",
    "待核实",
    "需确认",
    "需复核",
    "需修订",
    "存疑",
    "管理人表示",
    "基金经理表示",
    "团队描述",
    "团队承认",
    "现场表述",
    "会上提到",
    "路演中表示",
    "录音中称",
)


def load_json(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise RuntimeError(f"无法读取JSON：{path}（{exc}）") from exc


def paragraph_records(document_xml: bytes) -> list[dict[str, Any]]:
    root = ET.fromstring(document_xml)
    records: list[dict[str, Any]] = []
    for paragraph in root.findall(".//w:body//w:p", NS):
        records.append(
            {
                "text": template_store.text_of(paragraph),
                "style_id": template_store.paragraph_style_id(paragraph),
                "has_drawing": paragraph.find(".//w:drawing", NS) is not None
                or paragraph.find(".//w:pict", NS) is not None,
            }
        )
    return records


def package_part_hashes(archive: zipfile.ZipFile) -> dict[str, str]:
    names = set(archive.namelist())
    protected_prefixes = ("word/header", "word/footer", "word/theme/")
    protected_names = {"word/styles.xml", "word/numbering.xml", "word/settings.xml", "word/fontTable.xml"}
    return {
        name: template_store.sha256_bytes(archive.read(name))
        for name in sorted(names)
        if name in protected_names or name.startswith(protected_prefixes)
    }


def validate_relationships(archive: zipfile.ZipFile) -> list[str]:
    rel_path = "word/_rels/document.xml.rels"
    if rel_path not in archive.namelist():
        return []
    root = ET.fromstring(archive.read(rel_path))
    names = set(archive.namelist())
    missing: list[str] = []
    for relationship in root.findall(f"{{{REL_NS}}}Relationship"):
        if relationship.get("TargetMode") == "External":
            continue
        target = relationship.get("Target")
        if not target:
            continue
        resolved = PurePosixPath("word") / PurePosixPath(target)
        normalized = str(resolved)
        while "/../" in normalized:
            normalized = re.sub(r"[^/]+/\.\./", "", normalized, count=1)
        normalized = normalized.lstrip("/")
        if normalized not in names:
            missing.append(normalized)
    return missing


def verify_bound_json(path: Path, docx_sha: str, accepted_status: set[str]) -> tuple[list[str], list[str]]:
    errors: list[str] = []
    warnings: list[str] = []
    payload = load_json(path)
    bound_sha = payload.get("docx_sha256") or payload.get("document_sha256") or payload.get("output_sha256")
    if bound_sha and bound_sha != docx_sha:
        errors.append(f"{path.name}绑定的是旧DOCX SHA-256：{bound_sha}")
    if not bound_sha:
        warnings.append(f"{path.name}没有DOCX SHA绑定字段")
    status = str(payload.get("final_status") or payload.get("status") or "").lower()
    if not status:
        warnings.append(f"{path.name}没有明确审计状态")
    elif status not in {value.lower() for value in accepted_status}:
        errors.append(f"{path.name}状态不是通过：{status}")
    if payload.get("issues"):
        errors.append(f"{path.name}仍记录问题：{len(payload['issues'])}项")
    return errors, warnings


def validate(args: argparse.Namespace) -> dict[str, Any]:
    docx = Path(args.docx).expanduser().resolve()
    receipt_path = Path(args.template_receipt).expanduser().resolve()
    errors: list[str] = []
    warnings: list[str] = []
    checks: dict[str, Any] = {}

    if not docx.is_file():
        raise RuntimeError(f"DOCX不存在：{docx}")
    receipt = load_json(receipt_path)
    if receipt.get("skill_id") != template_store.SKILL_ID:
        errors.append("模板副本回执属于另一个Skill")

    docx_sha = template_store.sha256_file(docx)
    template_path = Path(receipt.get("template_path", ""))
    if not template_path.is_file():
        errors.append(f"回执中的注册模板不存在：{template_path}")
    elif template_store.sha256_file(template_path) != receipt.get("template_sha256"):
        errors.append("注册模板SHA-256已变化")

    try:
        with zipfile.ZipFile(docx) as archive:
            bad_member = archive.testzip()
            if bad_member:
                errors.append(f"DOCX ZIP损坏：{bad_member}")
            names = set(archive.namelist())
            for required in ("[Content_Types].xml", "word/document.xml", "word/styles.xml"):
                if required not in names:
                    errors.append(f"DOCX缺少必要部件：{required}")
            if errors:
                return build_result(docx, docx_sha, errors, warnings, checks)

            document_xml = archive.read("word/document.xml")
            records = paragraph_records(document_xml)
            texts = [item["text"] for item in records if item["text"]]
            full_text = "\n".join(texts)
            checks["nonempty_paragraphs"] = len(texts)
            checks["drawing_paragraphs"] = sum(1 for item in records if item["has_drawing"])

            contract = receipt.get("heading_contract", [])
            contract_texts = [item["text"] for item in contract]
            heading_positions: list[int] = []
            for heading in contract_texts:
                positions = [index for index, text in enumerate(texts) if text == heading]
                if len(positions) != 1:
                    errors.append(f"模板小标题必须恰好出现一次：{heading}（实际{len(positions)}次）")
                elif positions:
                    heading_positions.append(positions[0])
            if heading_positions != sorted(heading_positions):
                errors.append("模板小标题顺序发生变化")
            checks["heading_contract"] = contract_texts

            current_protected = package_part_hashes(archive)
            expected_protected = receipt.get("structure", {}).get("protected_part_sha256", {})
            changed_parts = sorted(
                name
                for name in set(current_protected) | set(expected_protected)
                if current_protected.get(name) != expected_protected.get(name)
            )
            if changed_parts:
                errors.append(f"模板受保护OOXML部件发生变化：{', '.join(changed_parts)}")
            checks["protected_parts_unchanged"] = not changed_parts

            missing_relationship_targets = validate_relationships(archive)
            if missing_relationship_targets:
                errors.append(f"DOCX relationship指向缺失部件：{', '.join(missing_relationship_targets)}")
            checks["relationships_valid"] = not missing_relationship_targets

            found_forbidden = sorted({marker for marker in FORBIDDEN_BODY_MARKERS if marker in full_text})
            if found_forbidden:
                errors.append(f"正文含禁用流程/旁述措辞：{', '.join(found_forbidden)}")
            checks["forbidden_markers"] = found_forbidden

            spacing_patterns = {
                "cjk_before_ascii": r"[\u3400-\u9fff][ \t\u00a0]+[A-Za-z0-9]",
                "ascii_before_cjk": r"[A-Za-z0-9][ \t\u00a0]+[\u3400-\u9fff]",
            }
            spacing_hits = {
                name: sorted(set(re.findall(pattern, full_text)))
                for name, pattern in spacing_patterns.items()
                if re.search(pattern, full_text)
            }
            if spacing_hits:
                errors.append("正文存在中文与英文/数字之间的多余空格")
            checks["spacing_hits"] = spacing_hits

            q_numbers = [int(value) for value in re.findall(r"(?m)^Q(\d+)[:：]", full_text)]
            a_numbers = [int(value) for value in re.findall(r"(?m)^A(\d+)[:：]", full_text)]
            if q_numbers or a_numbers:
                expected = list(range(1, max(q_numbers + a_numbers) + 1))
                if q_numbers != expected or a_numbers != expected:
                    errors.append(f"Q&A编号不连续或不成对：Q={q_numbers}，A={a_numbers}")
            checks["q_numbers"] = q_numbers
            checks["a_numbers"] = a_numbers

    except zipfile.BadZipFile as exc:
        errors.append(f"文件不是有效DOCX：{exc}")
    except ET.ParseError as exc:
        errors.append(f"DOCX XML无法解析：{exc}")

    optional_bindings = [
        (args.semantic_audit, {"pass", "passed", "complete"}),
        (args.content_coverage, {"pass", "passed", "complete"}),
        (args.render_manifest, {"pass", "passed", "complete", "rendered"}),
    ]
    for raw_path, accepted in optional_bindings:
        if raw_path:
            bound_errors, bound_warnings = verify_bound_json(Path(raw_path).expanduser().resolve(), docx_sha, accepted)
            errors.extend(bound_errors)
            warnings.extend(bound_warnings)

    if not args.semantic_audit:
        warnings.append("未提供独立语义审计；结构通过不能证明逐字稿内容完整")
    if not args.content_coverage:
        warnings.append("未提供内容覆盖审计；无法证明所有实质源单元都已映射到纪要")
    if not args.render_manifest:
        warnings.append("未提供渲染清单；结构通过不能证明逐页排版正常")

    return build_result(docx, docx_sha, errors, warnings, checks)


def build_result(
    docx: Path,
    docx_sha: str,
    errors: list[str],
    warnings: list[str],
    checks: dict[str, Any],
) -> dict[str, Any]:
    status = "fail" if errors else ("partial" if warnings else "pass")
    return {
        "schema_version": 1,
        "skill_id": template_store.SKILL_ID,
        "final_status": status,
        "docx_path": str(docx),
        "docx_sha256": docx_sha,
        "errors": errors,
        "warnings": warnings,
        "checks": checks,
    }


def main() -> int:
    parser = argparse.ArgumentParser(description="验证基金纪要DOCX及其模板继承关系。")
    parser.add_argument("--docx", required=True)
    parser.add_argument("--template-receipt", required=True)
    parser.add_argument("--semantic-audit")
    parser.add_argument("--content-coverage")
    parser.add_argument("--render-manifest")
    parser.add_argument("--json-output")
    args = parser.parse_args()
    try:
        result = validate(args)
    except RuntimeError as exc:
        result = {"schema_version": 1, "skill_id": template_store.SKILL_ID, "final_status": "fail", "errors": [str(exc)]}
    if args.json_output:
        template_store.atomic_write_json(Path(args.json_output).expanduser().resolve(), result)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return {"pass": 0, "partial": 2, "fail": 1}.get(result.get("final_status"), 1)


if __name__ == "__main__":
    raise SystemExit(main())
