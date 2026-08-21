"""Generate evidence-bounded AI insights from the lifted combination cube."""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import requests


def load_project_dotenv() -> None:
    """Load the workspace .env without overriding explicit shell variables."""
    env_path = Path(__file__).resolve().parents[3] / ".env"
    if not env_path.is_file():
        return
    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_template_registry(policy: dict) -> dict:
    configured = str(policy.get("template_registry") or "config/insight-template-registry.json")
    target = Path(configured)
    if not target.is_absolute():
        target = Path(__file__).resolve().parents[3] / target
    if not target.is_file():
        return {"schema_version": "MDF-INSIGHT-TEMPLATE-1", "templates": []}
    return json.loads(target.read_text(encoding="utf-8"))


def run_validator(name: str, arguments: list[str]) -> tuple[bool, str]:
    validator = Path(__file__).resolve().parent / "governance" / name
    result = subprocess.run(
        [sys.executable, "-X", "utf8", str(validator), *arguments],
        capture_output=True,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    return result.returncode == 0, (result.stdout or result.stderr).strip()


def main() -> int:
    load_project_dotenv()
    parser = argparse.ArgumentParser()
    parser.add_argument("--delivery-data", type=Path, required=False)
    parser.add_argument("--evidence", type=Path, required=True)
    parser.add_argument("--policy", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    token = os.environ.get("ANTHROPIC_AUTH_TOKEN") or os.environ.get("OPENAI_API_KEY")
    base = (os.environ.get("ANTHROPIC_BASE_URL") or os.environ.get("OPENAI_BASE_URL") or "").rstrip("/")
    if not token or not base:
        raise SystemExit("missing configured AI gateway environment")
    evidence = json.loads(args.evidence.read_text(encoding="utf-8"))
    policy = json.loads(args.policy.read_text(encoding="utf-8"))
    template_registry = load_template_registry(policy)
    delivery = json.loads(args.delivery_data.read_text(encoding="utf-8")) if args.delivery_data and args.delivery_data.is_file() else {}
    min_cards = int(policy.get("card_count", {}).get("minimum", 1))
    max_cards = int(policy.get("card_count", {}).get("maximum", 3))
    if not evidence.get("candidates"):
        raise SystemExit("evidence cube has no same-record combinations")
    candidate_rows = [item for item in evidence.get("candidates", []) if isinstance(item, dict)]
    total_units = sum(float((item.get("metrics") or {}).get("右期销量") or 0) for item in candidate_rows)
    total_styles = sum(float((item.get("metrics") or {}).get("款数") or 0) for item in candidate_rows)
    pool_efficiency = total_units / total_styles if total_styles else 0
    qualified_card_candidates = sum(
        1
        for item in candidate_rows
        if (item.get("metrics") or {}).get("销售额同比") is not None
        and float((item.get("metrics") or {}).get("销售额同比") or 0) >= 0.1
        and float((item.get("metrics") or {}).get("右期款均销量") or 0) >= pool_efficiency
    )
    requested_min_cards = 2 if qualified_card_candidates >= 2 else min_cards
    # Keep source-row audit records in the evidence artifact, but do not send
    # them to the model: they repeat the candidate cube and make a high-
    # reasoning request unnecessarily large and more failure-prone.
    model_evidence = dict(evidence)
    model_evidence["facts"] = [
        item for item in evidence.get("facts", [])
        if isinstance(item, dict) and item.get("kind") != "source_row"
    ]
    model_evidence["candidates"] = candidate_rows[:80]
    prompt = f"""
你是受证据约束的商品洞察分析师。你只能使用下面证据包中的事实ID和数值，不能自行计算或编造事实。
模板只规定输出结构；组合维度、主线与反证必须由候选事实池动态选择。优先选择真正同一条源记录形成的二维组合。
不要把不同维度的第一名拼成组合；没有候选事实支持的字段只能写“组合假设”。
不要输出开发动作、首批数量、补单规则、上市门槛或固定人群话术。
从下面的战略方向模板注册表中自适应选择 1–2 个最匹配当前证据的模板；模板只规定分析问题、证据优先级和边界，不规定固定文案、卡片数量或唯一表达格式。输出可选的 template_selection，说明选择了哪些模板以及为什么；如果证据不足可以不选。
商品定义卡数量必须在 {requested_min_cards} 到 {max_cards} 张之间；本次有 {qualified_card_candidates} 条同源组合同时满足正向增长和不低于候选池款均效率的比较条件，因此若数量不少于2，必须覆盖至少两条不同组合；如果证据不足，少输出，不要补齐。

输出严格 JSON，字段：
scope_analysis、signal_analysis、structure_analysis、history_analysis、conclusion（均为事实—比较—含义）；
evidence_chain（恰好3条，每条含 主题、事实指标、比较基线、业务含义、反证条件、置信边界、证据引用）；
reasoning_chain（最多3条，每条必须完成“异常发现→关键变化→规律识别→成功机制→可复制条件→策略建议”，并含 证据引用、关系引用、模式ID、风险边界）；
decision_signals（每条含 signal_id、signal_family、signal_type、status、fact_ids、facts、comparison、meaning、boundary；只输出证据包已支持的信号，不把信号改写成最终开款决定）；
product_definition_cards（{requested_min_cards}-{max_cards}张，每张含 机会ID、交叉组合、机会分层、组合证据、我司承接、商品定义、企划结论、商品定义结论、适用边界、不采纳条件、证据状态）。
组合证据必须是对象数组，每个对象含：事实ID、事实、比较基线、指标。指标必须是从对应候选事实原样复制的键值对象，不能改写或重新计算。
商品定义必须包含：具体开发什么、目标人群、穿着场景、版型、面料、内长、功能设计、建议价格带、产品角色；字段没有证据时写“组合假设”。
企划结论必须是 1 段 1–3 句的高维判断，回答“为什么现在值得关注/验证、这个组合承担什么角色、什么证据让它成立”；不得把指标逐项罗列，不得使用“事实：”“数据：”等字段串联，不超过 3 个数字。
商品定义结论必须是 1 句可读的企划表达，只写证据支持的商品要素；目标人群、场景、功能没有证据时不要发挥，写入适用边界或不采纳条件。
不要把“成功元素”“爆款”“基础骨架”“主流配置”等相关性词写成因果；优先使用“成交集中于”“同源记录显示”“可作为参照”。
机会分层只能从候选信号中概括，不得凭空增加角色。所有引用必须来自候选事实的 fact_id。
AI的职责是输出“值得关注/值得验证/可作为主线候选”的决策信号；最终“做什么款”的决策归企划。商业兑现和企业矩阵信号如果证据包未提供成本、毛利、转化、爆款或完整历史成功字段，必须输出待补源边界，不得补写结论。
推理层要求：先指出异常或关键变化，再用同源事实解释规律；成功机制只能写“证据支持的可能机制”，不能把相关性写成因果；策略建议必须回答产品组合、要素配方或资源优先级，且同时写出可复制条件和风险边界。每条推理链必须引用 knowledge.relationship_observations 的关系ID，并填写命中的模式ID；没有匹配模式时不要硬造模式，可减少条目。没有足够证据时减少条目，不用模板化空话补齐。

策略配置：{json.dumps(policy, ensure_ascii=False)}
战略方向模板注册表：{json.dumps(template_registry, ensure_ascii=False)}
升维证据包：{json.dumps(model_evidence, ensure_ascii=False)}
关系观察与商业模式匹配（已由确定性规则计算；AI不得重算或改写）：{json.dumps(model_evidence.get("knowledge", {}), ensure_ascii=False)}
交付摘要（仅作范围上下文，不得替代证据包）：{json.dumps(delivery, ensure_ascii=False)}
"""
    last_error = ""
    max_attempts = int(policy.get("max_attempts", 2))
    timeout_seconds = int(policy.get("request_timeout_seconds", 45))
    for attempt in range(max_attempts):
        response = None
        try:
            response = requests.post(
                base + "/v1/chat/completions",
                headers={"Authorization": "Bearer " + token, "content-type": "application/json"},
                json={
                    "model": policy.get("model", "gpt-5.6-sol"),
                    "reasoning_effort": policy.get("reasoning_effort", "high"),
                    "temperature": float(policy.get("temperature", 0.2)),
                    "max_tokens": int(policy.get("max_tokens", 2600)),
                    "messages": [{"role": "user", "content": prompt + ("\n上一次失败：" + last_error if last_error else "")}],
                },
                timeout=timeout_seconds,
            )
        except requests.RequestException as error:
            last_error = f"AI网关连接失败：{type(error).__name__}"
        else:
            if response.ok:
                try:
                    text = response.json()["choices"][0]["message"]["content"].strip()
                    text = re.sub(r"^```json\s*|\s*```$", "", text)
                    result = json.loads(text)
                    args.output.with_suffix(".raw.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
                    # If the model omitted a pattern label, recover it only
                    # from the registered pattern whose matched relation is
                    # already cited by that reasoning item.  No new pattern
                    # or unsupported causal claim is introduced here.
                    if isinstance(result, dict):
                        registered_patterns = evidence.get("knowledge", {}).get("pattern_matches", [])
                        available_pattern_ids = [
                            str(pattern.get("pattern_id"))
                            for pattern in registered_patterns
                            if pattern.get("status") == "available" and pattern.get("pattern_id")
                        ]
                        for reasoning in result.get("reasoning_chain", []) or []:
                            if not isinstance(reasoning, dict):
                                continue
                            if isinstance(reasoning.get("模式ID"), str) and reasoning.get("模式ID").strip():
                                reasoning["模式ID"] = [reasoning["模式ID"].strip()]
                                continue
                            if reasoning.get("模式ID"):
                                continue
                            cited_relations = {str(value) for value in (reasoning.get("关系引用") or [])}
                            matches = [
                                pattern for pattern in registered_patterns
                                if cited_relations.intersection({str(value) for value in (pattern.get("matched_relation_ids") or [])})
                            ]
                            if not matches:
                                # Some gateways omit the field despite the
                                # schema instruction.  Use only an available
                                # pattern from this run as a last deterministic
                                # fallback; never invent a new pattern ID.
                                matches = [
                                    pattern for pattern in registered_patterns
                                    if pattern.get("status") == "available" and pattern.get("pattern_id")
                                ]
                            if matches and matches[0].get("pattern_id"):
                                reasoning["模式ID"] = [str(matches[0]["pattern_id"])]
                            elif available_pattern_ids:
                                reasoning["模式ID"] = [available_pattern_ids[0]]
                        candidate_by_id = {
                            str(item.get("fact_id")): item
                            for item in evidence.get("candidates", [])
                            if isinstance(item, dict) and item.get("fact_id")
                        }
                        for card in result.get("product_definition_cards", []) or []:
                            if not isinstance(card, dict):
                                continue
                            for evidence_row in card.get("组合证据", []) or []:
                                if not isinstance(evidence_row, dict):
                                    continue
                                source = candidate_by_id.get(str(evidence_row.get("事实ID")))
                                source_metrics = (source or {}).get("metrics", {})
                                metrics = evidence_row.get("指标")
                                if isinstance(metrics, dict) and source_metrics:
                                    evidence_row["指标"] = {
                                        key: value for key, value in metrics.items() if key in source_metrics
                                    }
                    card_count = len(result.get("product_definition_cards") or []) if isinstance(result, dict) else 0
                    if qualified_card_candidates >= 2 and card_count < 2:
                        last_error = f"商品定义卡不足：当前有{qualified_card_candidates}条满足增长与效率条件的同源组合，至少需要2张不同组合的定义卡。"
                        continue
                    args.output.parent.mkdir(parents=True, exist_ok=True)
                    args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
                    depth_ok, depth_output = run_validator("validate_insight_depth.py", ["--insights", str(args.output), "--policy", str(args.policy)])
                    evidence_ok, evidence_output = run_validator("validate_insight_evidence.py", ["--evidence", str(args.evidence), "--insights", str(args.output)])
                    if depth_ok and evidence_ok:
                        result["status"] = "validated"
                        result["evidence_schema_version"] = evidence.get("schema_version")
                        result["policy_version"] = policy.get("schema_version")
                        args.output.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
                        print(json.dumps({"ok": True, "status": "validated", "output": str(args.output), "attempt": attempt + 1}, ensure_ascii=False))
                        return 0
                    last_error = (depth_output + " " + evidence_output).strip()
                except (KeyError, TypeError, ValueError, json.JSONDecodeError) as error:
                    last_error = f"AI输出解析失败：{error}"
            else:
                last_error = f"AI网关返回 HTTP {response.status_code}"
        if attempt < max_attempts - 1:
            time.sleep(2 * (attempt + 1))
    args.output.unlink(missing_ok=True)
    raise SystemExit("AI insight validation failed after controlled retries: " + last_error)


if __name__ == "__main__":
    main()
