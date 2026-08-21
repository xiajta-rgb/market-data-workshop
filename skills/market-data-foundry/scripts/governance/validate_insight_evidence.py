"""Validate that AI insight claims cite only the generated evidence cube."""
from __future__ import annotations

import argparse
import json
from pathlib import Path


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--insights", type=Path, required=True)
    args = parser.parse_args()
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    insights = json.loads(args.insights.read_text(encoding="utf-8"))
    candidates = {str(item.get("fact_id")): item for item in evidence.get("candidates", [])}
    valid_ids = set(candidates)
    valid_ids.update(str(item.get("fact_id")) for item in evidence.get("facts", []))
    knowledge = evidence.get("knowledge", {}) or {}
    valid_relation_ids = {str(item.get("relation_id")) for item in knowledge.get("relationship_observations", []) if item.get("relation_id")}
    valid_pattern_ids = {str(item.get("pattern_id")) for item in knowledge.get("pattern_matches", []) if item.get("pattern_id")}
    errors: list[str] = []
    refs: list[str] = []
    for index, item in enumerate(insights.get("evidence_chain", []), 1):
        values = item.get("证据引用", item.get("evidence_refs", []))
        if not isinstance(values, list) or not values:
            errors.append(f"证据链第{index}条缺少证据引用")
            continue
        refs.extend(str(value) for value in values)
    for index, item in enumerate(insights.get("reasoning_chain", []), 1):
        values = item.get("证据引用", []) if isinstance(item, dict) else []
        if not isinstance(values, list) or not values:
            errors.append(f"推理链第{index}条缺少证据引用")
            continue
        refs.extend(str(value) for value in values)
        relation_refs = item.get("关系引用", []) if isinstance(item, dict) else []
        pattern_ids = item.get("模式ID", []) if isinstance(item, dict) else []
        if not isinstance(relation_refs, list) or not relation_refs:
            errors.append(f"推理链第{index}条缺少关系引用")
        else:
            unknown_relations = sorted({str(value) for value in relation_refs if str(value) not in valid_relation_ids})
            if unknown_relations:
                errors.append(f"推理链第{index}条存在未注册关系ID：" + "、".join(unknown_relations[:8]))
        if not isinstance(pattern_ids, list) or not pattern_ids:
            errors.append(f"推理链第{index}条缺少模式ID")
        else:
            unknown_patterns = sorted({str(value) for value in pattern_ids if str(value) not in valid_pattern_ids})
            if unknown_patterns:
                errors.append(f"推理链第{index}条存在未注册模式ID：" + "、".join(unknown_patterns[:8]))
    for index, signal in enumerate(insights.get("decision_signals", []), 1):
        values = signal.get("fact_ids", []) if isinstance(signal, dict) else []
        if not isinstance(values, list) or not values:
            errors.append(f"决策信号第{index}条缺少事实ID")
            continue
        refs.extend(str(value) for value in values)
    for index, card in enumerate(insights.get("product_definition_cards", []), 1):
        evidence_rows = card.get("组合证据", [])
        if not isinstance(evidence_rows, list) or not evidence_rows:
            errors.append(f"商品定义卡第{index}张缺少组合证据")
            continue
        for row in evidence_rows:
            if not isinstance(row, dict) or not row.get("事实ID"):
                errors.append(f"商品定义卡第{index}张存在无事实ID证据")
                continue
            fact_id = str(row["事实ID"])
            candidate = candidates.get(fact_id)
            if candidate is None:
                refs.append(fact_id)
                continue
            metrics = row.get("指标")
            if not isinstance(metrics, dict) or not metrics:
                errors.append(f"商品定义卡第{index}张的事实 {fact_id} 缺少结构化指标")
            else:
                source_metrics = candidate.get("metrics", {})
                for key, value in metrics.items():
                    if key not in source_metrics:
                        errors.append(f"事实 {fact_id} 引用了候选事实不存在的指标 {key}")
                        continue
                    source_value = source_metrics.get(key)
                    if isinstance(source_value, (int, float)) and isinstance(value, (int, float)):
                        if abs(float(source_value) - float(value)) > 1e-9:
                            errors.append(f"事实 {fact_id} 的指标 {key} 与证据包不一致")
                    elif source_value != value:
                        errors.append(f"事实 {fact_id} 的指标 {key} 与证据包不一致")
            refs.append(str(row["事实ID"]))
    unknown = sorted({ref for ref in refs if ref not in valid_ids})
    if unknown:
        errors.append("存在未在证据包注册的事实ID：" + "、".join(unknown[:12]))
    if not refs:
        errors.append("洞察没有任何事实引用")
    result = {"ok": not errors, "errors": errors, "referenced_fact_count": len(set(refs)), "evidence_fact_count": len(valid_ids)}
    print(json.dumps(result, ensure_ascii=False))
    return 0 if not errors else 1


if __name__ == "__main__":
    raise SystemExit(main())
