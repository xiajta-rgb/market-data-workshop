"""DOCX report delivery workflow, isolated from market calculations."""
from __future__ import annotations
import json
from pathlib import Path

def run(args, *, load_approval, validate_sources, write_report, write_review, outlier_counter, concentration_labeler):
    validate_sources(load_approval(args.analysis_approval)); summary = json.loads(Path(args.summary).read_text(encoding="utf-8")); output = Path(args.output)
    if output.suffix.lower() != ".docx": raise ValueError("report 仅支持 .docx；云端简报请按交付组件流程写入飞书 Docx")
    audit = write_report(summary, output, outlier_counter=outlier_counter, concentration_labeler=concentration_labeler); visual = write_review(output, audit, artifact_type="report_document", delivery=True)
    print(json.dumps({"ok": True, "output": str(output), "run_id": summary.get("run_id"), "visual_review": str(visual)}, ensure_ascii=False)); return 0
