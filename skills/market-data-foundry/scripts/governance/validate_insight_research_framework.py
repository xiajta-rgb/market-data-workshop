"""Validate the human-readable insight research framework and registry links."""
from __future__ import annotations

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[4]


def load(name: str) -> dict:
    path = ROOT / "config" / name
    return json.loads(path.read_text(encoding="utf-8"))


def main() -> int:
    framework = load("insight-research-framework.json")
    rules = load("relationship-rule-registry.json")
    patterns = load("business-pattern-registry.json")
    errors: list[str] = []

    questions = framework.get("research_questions", [])
    required_question_keys = {"id", "dimension", "question", "decision", "metrics", "baseline", "evidence", "counterevidence"}
    if len(questions) < 8:
        errors.append("研究问题少于 8 个，框架覆盖不足")
    for item in questions:
        missing = sorted(required_question_keys - set(item))
        if missing:
            errors.append(f"研究问题 {item.get('id', '<unknown>')} 缺字段: {', '.join(missing)}")
        if not item.get("metrics"):
            errors.append(f"研究问题 {item.get('id', '<unknown>')} 没有关键指标")

    case_schema = framework.get("case_record_schema", {})
    for field in ("case_id", "source_type", "source_date", "problem", "action", "result", "failure_or_counterevidence", "review_status"):
        if field not in case_schema.get("required", []):
            errors.append(f"案例结构缺少必填字段: {field}")

    if rules.get("coverage", {}).get("implemented_rule_count") != len(rules.get("rules", [])):
        errors.append("关系规则的 implemented_rule_count 与 rules 数量不一致")
    if patterns.get("pattern_catalog_scope", {}).get("implemented_pattern_count") != len(patterns.get("patterns", [])):
        errors.append("商业模式的 implemented_pattern_count 与 patterns 数量不一致")
    for pattern in patterns.get("patterns", []):
        for field in ("research_questions", "evidence_required", "boundary"):
            if not pattern.get(field):
                errors.append(f"商业模式 {pattern.get('id', '<unknown>')} 缺少 {field}")

    if errors:
        print(json.dumps({"ok": False, "errors": errors}, ensure_ascii=False))
        return 1
    print(json.dumps({"ok": True, "research_question_count": len(questions), "rule_count": len(rules.get('rules', [])), "pattern_count": len(patterns.get('patterns', []))}, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
