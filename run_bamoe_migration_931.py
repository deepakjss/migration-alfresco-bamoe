#!/usr/bin/env python3
"""
Workspace-local Alfresco/Activiti -> BAMOE 9.3.1 BPMN migration runner.

Keeps execution entrypoint inside migration-workspace while reusing the
shared converter implementation.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List


def _load_module(module_path: Path, module_name: str):
    spec = importlib.util.spec_from_file_location(module_name, str(module_path))
    if spec is None or spec.loader is None:
        raise RuntimeError(f"Cannot import module: {module_path}")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _discover(input_path: Path, recursive: bool, pattern: str) -> List[Path]:
    if input_path.is_file():
        return [input_path]
    if not input_path.is_dir():
        return []
    matcher = input_path.rglob if recursive else input_path.glob
    return sorted([p for p in matcher(pattern) if p.is_file()])


def _output_name(source: Path, suffix: str) -> str:
    stem = source.name
    for ext in (".bpmn20.xml", ".bpmn2", ".bpmn", ".xml"):
        if stem.endswith(ext):
            stem = stem[: -len(ext)]
            break
    return f"{stem}{suffix}.bpmn"


def _bamoe_defaults() -> Dict[str, Any]:
    return {
        "pam_compatibility": True,
        "pam_assignment_attributes": True,
        "map_formKey_to_taskName": False,
        "normalize_condition_expression": False,
        "set_condition_as_flow_name": True,
        "preserve_bpmndi_layout": True,
        "preserve_documentation": True,
        "preserve_extension_elements": True,
    }


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Run BAMOE 9.3.1 migration from migration-workspace",
    )
    parser.add_argument("--input", required=True, help="Input BPMN file or directory")
    parser.add_argument("--out-dir", default="", help="Output directory (default: input location)")
    parser.add_argument("--recursive", action="store_true", help="Recursive scan when input is directory")
    parser.add_argument("--pattern", default="*.bpmn20.xml", help="Input file glob pattern")
    parser.add_argument("--suffix", default="-bamoe931", help="Output suffix before .bpmn")
    parser.add_argument("--report", default="", help="JSON report path")
    args = parser.parse_args()

    script_dir = Path(__file__).resolve().parent
    converter_path = script_dir / "convert_alfresco_to_jbpm.py"
    if not converter_path.exists():
        print(f"[bamoe931] converter not found: {converter_path}", file=sys.stderr)
        return 2

    converter = _load_module(converter_path, "bamoe931_converter_local")
    input_path = Path(args.input).resolve()
    sources = _discover(input_path, args.recursive, args.pattern)
    if not sources:
        print(f"[bamoe931] no inputs found at: {input_path}", file=sys.stderr)
        return 2

    out_dir = Path(args.out_dir).resolve() if args.out_dir else (input_path.parent if input_path.is_file() else input_path)
    out_dir.mkdir(parents=True, exist_ok=True)

    results: List[Dict[str, Any]] = []
    print(f"[bamoe931] Found {len(sources)} file(s).")
    for src in sources:
        out_file = out_dir / _output_name(src, args.suffix)
        print(f"[bamoe931] Migrating {src.name} -> {out_file.name}")
        try:
            text = src.read_text(encoding="utf-8", errors="replace")
            xml, report_entries = converter.convert_alfresco_to_jbpm_bpmn(text, _bamoe_defaults())
            if not xml:
                raise RuntimeError("converter returned empty output")
            out_file.write_text(xml, encoding="utf-8")
            status = "PASS"
            error = ""
            if hasattr(converter, "_parse_xml_relaxed") and hasattr(converter, "_coverage_summary"):
                in_root = converter._parse_xml_relaxed(text)
                out_root = converter.ET.fromstring(xml)
                coverage = converter._coverage_summary(in_root, out_root) if in_root is not None else {}
                risk = converter._migration_risk_summary(in_root) if in_root is not None else {}
            else:
                coverage = {}
                risk = {}
        except Exception as exc:
            status = "FAILED"
            error = str(exc)
            coverage = {}
            risk = {}
            report_entries = []

        results.append(
            {
                "source": str(src),
                "output": str(out_file),
                "status": status,
                "error": error,
                "coverage": coverage,
                "risk": risk,
                "report_entries": report_entries,
            }
        )

    passed = sum(1 for r in results if r["status"] == "PASS")
    failed = len(results) - passed
    summary = {
        "run_at_utc": datetime.utcnow().isoformat(timespec="seconds") + "Z",
        "bamoe_version": "9.3.1",
        "input": str(input_path),
        "out_dir": str(out_dir),
        "total": len(results),
        "passed": passed,
        "failed": failed,
        "results": results,
    }

    report_path = Path(args.report).resolve() if args.report else out_dir / "bamoe-931-migration-report.json"
    report_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    print(f"[bamoe931] Report: {report_path}")

    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
