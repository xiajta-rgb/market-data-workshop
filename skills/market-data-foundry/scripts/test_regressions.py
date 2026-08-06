#!/usr/bin/env python3
"""Regression checks for numerical and Base-publication safety gates."""
from __future__ import annotations

import argparse
import csv
import json
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
REPO = ROOT.parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import market_data  # noqa: E402
import market_profile  # noqa: E402
from foundry_core import concentration_metrics, normalized_key  # noqa: E402


def cross_year_season_is_anchored() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        planning_path = directory / "analysis-plan.json"
        market_data.analysis_plan(argparse.Namespace(inputs=[str(REPO / "fixtures" / "cross-year-market.csv")], key="ASIN", output=str(planning_path)))
        planning = json.loads(planning_path.read_text(encoding="utf-8"))
        decision_path = directory / "analysis-decision.json"
        decision_path.write_text(json.dumps({"plan_hash": planning["plan_hash"], "reviewer": "test", "approval_id": "AP-0", "selected_pivot_ids": ["B1"], "period_confirmation": {"include_full_year": False, "include_seasonal": True, "seasonal_months": [11, 12, 1], "annual_year_rule": ""}}), encoding="utf-8")
        approval_path = directory / "analysis-approval.json"
        market_data.analysis_approve(argparse.Namespace(plan=str(planning_path), decision=str(decision_path), output=str(approval_path)))
        output = directory / "merged.csv"
        market_profile.merge(argparse.Namespace(
            market=str(REPO / "fixtures" / "cross-year-market.csv"), analysis_mode="seasonal", peak_months="11,12,1",
            history_sales=str(REPO / "fixtures" / "cross-year-sales.csv"), history_revenue=str(REPO / "fixtures" / "cross-year-revenue.csv"),
            attribute_field=[], analysis_approval=str(approval_path), output=str(output),
        ))
        with output.open("r", encoding="utf-8-sig", newline="") as source:
            rows = list(csv.DictReader(source))
        first = rows[0]
        assert first["2024年旺季(11-12-01)月均销量"] == "20.0", first
        assert first["2025年旺季(11-12-01)月均销量"] == "50.0", first


def historical_pivot_keeps_seasonal_and_full_year_metrics() -> None:
    """Guard the Amazon module's complete professional pivot field family."""
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        market = directory / "market.csv"
        sales = directory / "sales.csv"
        revenue = directory / "revenue.csv"
        months = [f"{year}-{month:02d}" for year in (2024, 2025) for month in range(1, 13)]
        market.write_text("ASIN,品牌,小类目,价格($)\nA1,A,Shorts,20\nA2,B,Shorts,30\n", encoding="utf-8")
        sales.write_text("ASIN," + ",".join(months) + "\nA1," + ",".join(["10"] * 12 + ["20"] * 12) + "\nA2," + ",".join(["20"] * 12 + ["40"] * 12) + "\n", encoding="utf-8")
        revenue.write_text("ASIN," + ",".join(months) + "\nA1," + ",".join(["100"] * 12 + ["300"] * 12) + "\nA2," + ",".join(["400"] * 12 + ["1000"] * 12) + "\n", encoding="utf-8")
        planning_path = directory / "plan.json"
        market_data.analysis_plan(argparse.Namespace(inputs=[str(market)], key="ASIN", output=str(planning_path)))
        planning = json.loads(planning_path.read_text(encoding="utf-8"))
        decision = directory / "decision.json"
        decision.write_text(json.dumps({"plan_hash": planning["plan_hash"], "reviewer": "test", "approval_id": "AP-HIST", "selected_pivot_ids": ["B1"], "period_confirmation": {"include_full_year": True, "include_seasonal": True, "seasonal_months": [6, 7, 8], "annual_year_rule": "previous_two_complete_calendar_years"}}), encoding="utf-8")
        approval = directory / "approval.json"
        market_data.analysis_approve(argparse.Namespace(plan=str(planning_path), decision=str(decision), output=str(approval)))
        merged = directory / "merged.csv"
        market_profile.merge(argparse.Namespace(market=str(market), analysis_mode="seasonal_full", peak_months="6,7,8", history_sales=str(sales), history_revenue=str(revenue), attribute_field=[], analysis_approval=str(approval), output=str(merged)))
        output_dir = directory / "pivot"
        market_profile.pivot(argparse.Namespace(input=str(merged), rows="品牌", metrics="", price_band="", analysis_approval=str(approval), output_dir=str(output_dir)))
        with (output_dir / "pivot_01.csv").open("r", encoding="utf-8-sig", newline="") as source:
            row = next(csv.DictReader(source))
        required = {
            "商品款数", "2024年旺季(06-07-08)月均销量", "2025年旺季(06-07-08)月均销售额($)",
            "2024年01-12月总销量", "2025年01-12月总销售额($)",
            "2025 vs 2024 旺季销量同比", "2025 vs 2024 旺季销售额同比",
            "2025 vs 2024 全年销量同比", "2025 vs 2024 全年销售额同比",
            "2025年旺季(06-07-08)月均款均销量", "2025年01-12月全年均价($)",
        }
        assert required.issubset(row), required - set(row)
        assert row["2025 vs 2024 旺季销量同比"] == "1.0", row
        assert row["2025 vs 2024 全年销售额同比"] == "1.5", row
        summary = json.loads((output_dir / "analysis_summary.json").read_text(encoding="utf-8"))
        assert summary["pivot_contract"]["mode"] == "historical_seasonal_full_required", summary
        assert summary["pivot_contract"]["validated"] is True, summary
        assert "商品款数" in summary["pivot_contract"]["required_derived_metrics"], summary
        restricted_dir = directory / "restricted-pivot"
        market_profile.pivot(argparse.Namespace(input=str(merged), rows="品牌", metrics=summary["metrics"][0], price_band="", analysis_approval=str(approval), output_dir=str(restricted_dir)))
        restricted = json.loads((restricted_dir / "analysis_summary.json").read_text(encoding="utf-8"))
        assert set(summary["pivot_contract"]["required_raw_metrics"]).issubset(restricted["metrics"]), restricted


def field_profile_uses_actual_annual_and_seasonal_columns() -> None:
    """Do not relabel field-fed seasonal observations as a rolling 12 months."""
    proposal = market_data.period_confirmation_proposal([market_data.season_signal(["季节"], [{"季节": "夏季"}])])
    assert proposal["recommended"]["seasonal_months"] == [6, 7, 8], proposal
    assert proposal["recommended"]["annual_year_rule"] == "previous_two_complete_calendar_years", proposal
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        source = directory / "field-profile.csv"
        source.write_text(
            "ASIN,Brand,2024年全年销量,FY2025 Units,2024年全年销售额,FY2025 GMV,2024年6月销量,2024-07 Units,2025年6月销量,2025-07 Units,2024年6月销售额,2024-07 Revenue,2025年6月销售额,2025-07 Revenue\n"
            "A1,A,120,240,1200,3600,10,20,30,50,100,200,450,750\n",
            encoding="utf-8",
        )
        plan = directory / "plan.json"
        market_data.analysis_plan(argparse.Namespace(inputs=[str(source)], key="ASIN", output=str(plan)))
        proposal = json.loads(plan.read_text(encoding="utf-8"))
        decision = directory / "decision.json"
        decision.write_text(json.dumps({"plan_hash": proposal["plan_hash"], "reviewer": "test", "approval_id": "AP-FIELD", "selected_pivot_ids": ["B1"], "period_confirmation": {"include_full_year": True, "include_seasonal": True, "seasonal_months": [6, 7], "annual_year_rule": "previous_two_complete_calendar_years"}}), encoding="utf-8")
        approval = directory / "approval.json"
        market_data.analysis_approve(argparse.Namespace(plan=str(plan), decision=str(decision), output=str(approval)))
        merged = directory / "merged.csv"
        market_profile.merge(argparse.Namespace(market=str(source), analysis_mode="current", peak_months="", history_sales="", history_revenue="", attribute_field=[], analysis_approval=str(approval), output=str(merged)))
        with merged.open("r", encoding="utf-8-sig", newline="") as handle:
            merged_row = next(csv.DictReader(handle))
        assert merged_row["2024年01-12月总销量"] == "120.0", merged_row
        assert merged_row["2025年旺季(06-07)月均销量"] == "40.0", merged_row
        output_dir = directory / "pivot"
        market_profile.pivot(argparse.Namespace(input=str(merged), rows="品牌", metrics="", price_band="", analysis_approval=str(approval), output_dir=str(output_dir)))
        summary = json.loads((output_dir / "analysis_summary.json").read_text(encoding="utf-8"))
        expected = {
            "2024年01-12月总销量", "2025年01-12月总销量",
            "2024年旺季(06-07)月均销量", "2025年旺季(06-07)月均销量",
            "2025 vs 2024 全年销量同比", "2025 vs 2024 旺季销量同比",
        }
        assert expected.issubset(summary["metrics"] + summary["pivots"][0]["derived_metrics"]), summary
        assert summary["period"]["mode"] == "field_profile", summary
        assert summary["results"][0]["2025年旺季(06-07)月均销量"] == 40.0, summary


def ambiguous_multi_year_question_is_unknown() -> None:
    metrics = ["2024年01-12月总销量", "2025年01-12月总销量"]
    assert market_data.metric_for_question(metrics, "销量概览") is None
    assert market_data.metric_for_question(metrics, "2025年销量概览") == "2025年01-12月总销量"


def shared_data_utilities_preserve_contract() -> None:
    assert normalized_key("  asin-1  ") == "ASIN-1"
    result = concentration_metrics([{"销量": 60}, {"销量": 30}, {"销量": 10}], "销量")
    assert result == {"metric": "销量", "total": 100.0, "CR3": 100.0, "CR5": 100.0, "CR10": 100.0, "HHI": 4600.0}, result
    assert concentration_metrics([{"销量": 0}], "销量")["status"] == "unknown"


def amazon_pivot_uses_shared_concentration() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        source = REPO / "fixtures" / "cross-year-market.csv"
        planning_path = directory / "analysis-plan.json"
        market_data.analysis_plan(argparse.Namespace(inputs=[str(source)], key="ASIN", output=str(planning_path)))
        planning = json.loads(planning_path.read_text(encoding="utf-8"))
        decision_path = directory / "analysis-decision.json"
        decision_path.write_text(json.dumps({"plan_hash": planning["plan_hash"], "reviewer": "test", "approval_id": "AP-SHARED", "selected_pivot_ids": ["B1"], "period_confirmation": {"include_full_year": True, "include_seasonal": False, "seasonal_months": [], "annual_year_rule": "previous_two_complete_calendar_years"}}), encoding="utf-8")
        approval_path = directory / "analysis-approval.json"
        market_data.analysis_approve(argparse.Namespace(plan=str(planning_path), decision=str(decision_path), output=str(approval_path)))
        output_dir = directory / "pivot"
        market_profile.pivot(argparse.Namespace(
            input=str(source), rows="Brand", metrics="Monthly Units", price_band="", analysis_approval=str(approval_path), output_dir=str(output_dir),
        ))
        summary = json.loads((output_dir / "analysis_summary.json").read_text(encoding="utf-8"))
        assert summary["concentration"] == [concentration_metrics(summary["results"], "Monthly Units")], summary


def publication_metadata_cannot_contradict_evidence() -> None:
    summary = {"period": {"mode": "seasonal", "months": [11, 12, 1]}}
    try:
        market_data.validate_period_alignment(summary, "年度", "2025 年全年")
    except ValueError:
        pass
    else:
        raise AssertionError("seasonal evidence must not be labeled as annual")
    market_data.validate_period_alignment(summary, "自定义", "2025 旺季(11-12-01)")
    assert "未分组" not in market_data.ACTIVE_RD_GROUPS
    assert "有效" not in market_data.PUBLICATION_STATUSES


def two_table_intake_requires_approved_merge_plan() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        plan_path = directory / "analysis-plan.json"
        market_data.analysis_plan(argparse.Namespace(inputs=[str(REPO / "fixtures" / "products.csv"), str(REPO / "fixtures" / "sales.csv")], key="ASIN", output=str(plan_path)))
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        assert plan["intake"]["mode"] == "merge" and plan["intake"]["source_roles"] == ["基础信息表", "销售销量表"], plan
        decision_path = directory / "decision.json"
        decision_path.write_text(json.dumps({"plan_hash": plan["plan_hash"], "reviewer": "test", "approval_id": "AP-2", "selected_pivot_ids": ["B1"], "period_confirmation": {"include_full_year": True, "include_seasonal": False, "seasonal_months": [], "annual_year_rule": "previous_two_complete_calendar_years"}}), encoding="utf-8")
        approval_path = directory / "approval.json"
        market_data.analysis_approve(argparse.Namespace(plan=str(plan_path), decision=str(decision_path), output=str(approval_path)))
        merged = directory / "merged.csv"
        market_data.merge(argparse.Namespace(inputs=[str(REPO / "fixtures" / "products.csv"), str(REPO / "fixtures" / "sales.csv")], key="ASIN", mode="join", duplicate_policy="error", analysis_approval=str(approval_path), output=str(merged)))
        assert merged.is_file()


def publication_requires_preflight_and_approval() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        source = directory / "source.csv"
        source.write_text("ASIN,品牌,小类目,销量,销售额\nA1,Brand A,Shorts,10,200\n", encoding="utf-8")
        planning_path = directory / "analysis-plan.json"
        market_data.analysis_plan(argparse.Namespace(inputs=[str(source)], key="ASIN", output=str(planning_path)))
        planning = json.loads(planning_path.read_text(encoding="utf-8"))
        decision_path = directory / "analysis-decision.json"
        decision_path.write_text(json.dumps({"plan_hash": planning["plan_hash"], "reviewer": "test", "approval_id": "AP-1", "selected_pivot_ids": ["B1"], "period_confirmation": {"include_full_year": True, "include_seasonal": False, "seasonal_months": [], "annual_year_rule": "previous_two_complete_calendar_years"}}), encoding="utf-8")
        approval_path = directory / "analysis-approval.json"
        market_data.analysis_approve(argparse.Namespace(plan=str(planning_path), decision=str(decision_path), output=str(approval_path)))
        pivot_dir = directory / "pivot"
        market_data.pivot(argparse.Namespace(input=str(source), rows="品牌", metrics="销量,销售额", sort_by=None, ascending=False, output_dir=str(pivot_dir), analysis_approval=str(approval_path)))
        workbook = directory / "final.xlsx"
        from openpyxl import Workbook
        book = Workbook()
        book.active.title = "合并明细"
        book.save(workbook)
        plan_path = directory / "plan.json"
        market_data.feishu(argparse.Namespace(
            summary=str(pivot_dir / "analysis_summary.json"), analysis_approval=str(approval_path), category_map="", scope_approval_file="", category_id="CAT-SHORTS",
            rd_group="男休闲", batch_no="US-SHORTS-20260801-01", completed_at="", period_type="月度", period="近30天截至 2026-08-01",
            purpose="市场类目分析", base_url="https://example.feishu.cn/base/base-token", workbook_file=str(workbook), online_workbook_url="https://example.feishu.cn/sheets/sht-token",
            report_url="https://example.feishu.cn/docx/doc-token", status="草稿", output=str(plan_path),
            visual_review_file="", report_visual_review_file="",
        ))
        live = {
            "base_url": "https://example.feishu.cn/base/base-token",
            "tables": {table["name"]: {"fields": [{"name": field["name"], "type": field["type"], "options": field.get("options", [])} for field in table["fields"]], "records": []} for table in market_data.FEISHU_SCHEMA["tables"]},
        }
        live["tables"]["T1 类目主表"]["records"] = [{"record_id": "rec-category", "fields": {"外部类目ID": "CAT-SHORTS", "类目名称": "Shorts", "类目层级": "三级", "市场容量（万元）": 100}}]
        live_path = directory / "live.json"
        live_path.write_text(json.dumps(live, ensure_ascii=False), encoding="utf-8")
        preflight_path = directory / "preflight.json"
        market_data.publication_preflight(argparse.Namespace(plan=str(plan_path), live_state=str(live_path), output=str(preflight_path)))
        result = json.loads(preflight_path.read_text(encoding="utf-8"))
        assert result["state"] == "awaiting_user_approval", result
        assert result["approval_hash"], result
        live["tables"]["T1 类目主表"]["records"] = []
        live_path.write_text(json.dumps(live, ensure_ascii=False), encoding="utf-8")
        assert market_data.publication_preflight(argparse.Namespace(plan=str(plan_path), live_state=str(live_path), output=str(preflight_path))) == 2
        missing = json.loads(preflight_path.read_text(encoding="utf-8"))
        assert missing["omitted_categories"][0]["external_category_id"] == "CAT-SHORTS", missing
        assert "不纳入" in missing["omitted_categories"][0]["reason"], missing
        live["tables"]["T1 类目主表"]["records"] = [{"record_id": "rec-category", "fields": {"外部类目ID": "CAT-SHORTS", "类目名称": "Shorts", "类目层级": "三级", "市场容量（万元）": 100}}]
        live["tables"]["T2 类目分析批次表"]["records"] = [{"record_id": "rec-existing", "fields": {"分析批次ID": "男休闲::US-SHORTS-20260801-01"}}]
        live_path.write_text(json.dumps(live, ensure_ascii=False), encoding="utf-8")
        assert market_data.publication_preflight(argparse.Namespace(plan=str(plan_path), live_state=str(live_path), output=str(preflight_path))) == 2
        blocked = json.loads(preflight_path.read_text(encoding="utf-8"))
        assert blocked["state"] == "blocked" and "已存在" in blocked["blockers"][0], blocked


def product_layout_uses_real_field_compatible_golden_sample() -> None:
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        source = REPO / "fixtures" / "product-layout-live-sample.csv"
        plan_path = directory / "plan.json"
        market_data.analysis_plan(argparse.Namespace(inputs=[str(source)], key="ASIN", output=str(plan_path)))
        plan = json.loads(plan_path.read_text(encoding="utf-8"))
        decision_path = directory / "decision.json"
        decision_path.write_text(json.dumps({"plan_hash": plan["plan_hash"], "reviewer": "test", "approval_id": "AP-LAYOUT", "selected_pivot_ids": ["B1"], "period_confirmation": {"include_full_year": False, "include_seasonal": True, "seasonal_months": [6, 7, 8], "annual_year_rule": ""}}), encoding="utf-8")
        approval_path = directory / "approval.json"
        market_data.analysis_approve(argparse.Namespace(plan=str(plan_path), decision=str(decision_path), output=str(approval_path)))
        plain_output = directory / "plain"
        market_profile.product_layout(argparse.Namespace(input=str(source), product_name_field="品名", category_field="商品品类", launch_field="最早上架", metric_field="销售额", period_label="来源字段未声明年度区间", image_field="图片", success_field="", success_values="", success_aggregation="", analysis_approval=str(approval_path), output_dir=str(plain_output)))
        plain = json.loads((plain_output / "product_layout_summary.json").read_text(encoding="utf-8"))
        assert plain["kpis"]["合并后款数"] == 12, plain
        assert plain["kpis"]["类目为空记录数"] == 1, plain
        assert plain["contract"]["success"]["status"] == "requires_confirmed_rule", plain
        assert plain["products"][0]["图片"].startswith("https://"), plain
        output = directory / "success"
        market_profile.product_layout(argparse.Namespace(input=str(source), product_name_field="品名", category_field="商品品类", launch_field="最早上架", metric_field="销售额", period_label="来源字段未声明年度区间", image_field="图片", success_field="爆款等级", success_values="爆款五级", success_aggregation="all", analysis_approval=str(approval_path), output_dir=str(output)))
        summary = json.loads((output / "product_layout_summary.json").read_text(encoding="utf-8"))
        assert summary["contract"]["success"]["status"] == "configured", summary
        assert all("成功率" in item for item in summary["category_layout"]), summary


def insight_depth_requires_auditable_three_chain_output() -> None:
    """A fluent paragraph cannot bypass the fixed insight contract."""
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        valid = {
            "scope_analysis": "样本包含174条有效明细，覆盖2024全年、2025全年及两组旺季月均字段；剔除记录均保留在证据清单中，因此结论仅适用于已给定的类目与周期。来源不包含全市场普查、利润或流量字段，因而不对市场份额、利润率和因果关系作推断。",
            "signal_analysis": "2025全年销量为200件、销售额为5000美元、均价25美元，较2024全年160件、4000美元、25美元增长25%；规模扩大来自销量提升，而非均价上行。款均销量从10件升至12件，说明在款数口径稳定时，动销效率也同步改善。",
            "structure_analysis": "主力价格带贡献3000美元销售额和120件销量，款均销量12件，高于全类目10件；但高价带均价40美元且款均销量仅6件，不能据此推断高价更有效。该结构仅反映给定样本内的成交分布，未纳入广告、折扣和库存差异。",
            "history_analysis": "我司历史款近一年销售额1200美元、销量50件，位于主力价格带；该表现证明既有款在该带存在成交记录，但未提供利润和流量字段，不能判断盈利原因。历史款样本也不能代表全部开发方向，需与市场结构和后续销售周期共同复核。",
            "conclusion": "综合看，2025全年销量200件较2024年160件增长25%，销售额由4000美元升至5000美元，类目均价保持25美元，款均销量由10件升至12件；市场增长主要来自动销效率改善，主力价格带支撑规模，我司历史款已有1200美元销售额验证，但利润与流量未提供。",
            "evidence_chain": [
                {"主题": "规模增长", "事实指标": "销量200件，销售额5000美元", "比较基线": "2024年销量160件、销售额4000美元", "业务含义": "规模增长由销量提升驱动", "反证条件": "后续销量回落且仅靠均价上涨", "置信边界": "仅覆盖已提供类目和周期"},
                {"主题": "价格带效率", "事实指标": "主力带款均销量12件", "比较基线": "类目款均销量10件，高价带6件", "业务含义": "主力带兼具规模和动销", "反证条件": "新增款后主力带效率低于类目", "置信边界": "未提供利润与投放数据"},
                {"主题": "历史款映射", "事实指标": "我司销售额1200美元、销量50件", "比较基线": "位于市场主力价格带", "业务含义": "已有同带成交验证", "反证条件": "同带后续销量持续低于市场", "置信边界": "不能据此推断盈利或因果"},
            ],
            "planning_design_conclusions": [
                {"决策主题": "价格带", "可采纳结论": "将25美元主力带作为企划优先方向", "数据依据": "主力带销量120件、销售额3000美元、款均销量12件，高于类目10件", "适用边界": "仅适用于给定类目和周期", "不采纳条件": "新款款均销量低于10件或无法落入该价格带"},
                {"决策主题": "开发效率", "可采纳结论": "优先验证主力带的核心版型", "数据依据": "2025全年销量200件较2024年160件增长25%，款均销量由10件升至12件", "适用边界": "未提供版型和成本字段", "不采纳条件": "组合测试未达到12件款均销量"},
                {"决策主题": "历史款", "可采纳结论": "保留已验证价格带的历史款映射作为开发参考", "数据依据": "我司历史款销量50件、销售额1200美元，位于主力价格带", "适用边界": "不能证明利润或因果", "不采纳条件": "后续同带销量持续低于市场基准"},
            ],
        }
        valid_path = directory / "valid-insights.json"
        valid_path.write_text(json.dumps(valid, ensure_ascii=False), encoding="utf-8")
        validator = ROOT / "scripts" / "validate_insight_depth.py"
        passed = subprocess.run([sys.executable, "-X", "utf8", str(validator), "--insights", str(valid_path)], capture_output=True, text=True, encoding="utf-8")
        assert passed.returncode == 0, passed.stdout + passed.stderr
        valid["evidence_chain"] = valid["evidence_chain"][:2]
        invalid_path = directory / "invalid-insights.json"
        invalid_path.write_text(json.dumps(valid, ensure_ascii=False), encoding="utf-8")
        blocked = subprocess.run([sys.executable, "-X", "utf8", str(validator), "--insights", str(invalid_path)], capture_output=True, text=True, encoding="utf-8")
        assert blocked.returncode != 0 and "缺少三条结论链" in blocked.stdout, blocked.stdout + blocked.stderr


def decision_lesson_pool_requires_two_independent_batches() -> None:
    """A single review may propose a lesson but can never alter the shared rule."""
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        review_paths = []
        for batch in ("batch-a", "batch-b"):
            review = directory / batch / "decision-review.json"
            review.parent.mkdir()
            review.write_text(json.dumps({"candidate_lessons": [{"rule_id": "decision-expression", "类型": "决策表达", "模块": "市场机会", "候选经验": "将数据展示改写为明确的企划取舍。"}]}, ensure_ascii=False), encoding="utf-8")
            review_paths.append(review)
        output = directory / "lesson-pool.json"
        tool = ROOT / "scripts" / "aggregate_decision_lessons.py"
        completed = subprocess.run([sys.executable, "-X", "utf8", str(tool), "--reviews", *(str(path) for path in review_paths), "--output", str(output)], capture_output=True, text=True, encoding="utf-8")
        assert completed.returncode == 0, completed.stdout + completed.stderr
        pool = json.loads(output.read_text(encoding="utf-8"))["candidate_pool"]
        assert pool[0]["status"] == "可人工晋升" and pool[0]["auto_promote"] is False and pool[0]["模块"] == "市场机会", pool


def decision_quality_rejects_data_display_without_project_choices() -> None:
    """Promoted rule: a numerical description without a decision must fail closed."""
    with tempfile.TemporaryDirectory() as temporary:
        directory = Path(temporary)
        data_path = directory / "delivery-data.json"
        insight_path = directory / "insights.json"
        data_path.write_text(json.dumps({"structure_summary": {"top_categories": [{"小类目": "A类", "销量": 100}], "price_bands": [{"价格段": "20-25美元", "销量": 100}]}, "history_structure_summary": {"by_product_category": [{"商品品类": "中裤", "销量": 50}]}}, ensure_ascii=False), encoding="utf-8")
        insight = {
            "scope_analysis": "本批市场包含100件销量和1000美元销售额，覆盖一个完整销售周期。",
            "signal_analysis": "市场销量100件、销售额1000美元、均价10美元，较上一周期增加10件。",
            "structure_analysis": "A类销量100件、销售额1000美元，20-25美元价格带销量100件、款均销量20件。",
            "history_analysis": "我司中裤销量50件、销售额500美元，较同类历史款增加5件。",
            "conclusion": "市场销量100件、销售额1000美元、均价10美元、款均销量20件，较上一周期增长10%。",
            "evidence_chain": [],
            "planning_design_conclusions": [
                {"可采纳结论": "分析20-25美元价格带", "数据依据": "销量100件"},
                {"可采纳结论": "研究中裤商品", "数据依据": "销售额500美元"},
                {"可采纳结论": "比较历史款", "数据依据": "款均销量20件"},
            ],
        }
        insight_path.write_text(json.dumps(insight, ensure_ascii=False), encoding="utf-8")
        tool = ROOT / "scripts" / "audit_decision_quality.py"
        blocked = subprocess.run([sys.executable, "-X", "utf8", str(tool), "--data", str(data_path), "--insights", str(insight_path), "--strict"], capture_output=True, text=True, encoding="utf-8")
        assert blocked.returncode != 0 and "市场机会没有形成明确项目取舍" in blocked.stdout, blocked.stdout + blocked.stderr
        insight["signal_analysis"] += "项目优先配置核心款资源。"
        insight["structure_analysis"] += "项目集中A类与20-25美元主线开发。"
        insight["history_analysis"] += "我司承接中裤平台并配置开发资源。"
        for item in insight["planning_design_conclusions"]:
            item["可采纳结论"] = "优先配置对应商品方向"
        insight_path.write_text(json.dumps(insight, ensure_ascii=False), encoding="utf-8")
        passed = subprocess.run([sys.executable, "-X", "utf8", str(tool), "--data", str(data_path), "--insights", str(insight_path), "--strict"], capture_output=True, text=True, encoding="utf-8")
        assert passed.returncode == 0, passed.stdout + passed.stderr


if __name__ == "__main__":
    cross_year_season_is_anchored()
    historical_pivot_keeps_seasonal_and_full_year_metrics()
    field_profile_uses_actual_annual_and_seasonal_columns()
    ambiguous_multi_year_question_is_unknown()
    shared_data_utilities_preserve_contract()
    amazon_pivot_uses_shared_concentration()
    publication_metadata_cannot_contradict_evidence()
    two_table_intake_requires_approved_merge_plan()
    publication_requires_preflight_and_approval()
    product_layout_uses_real_field_compatible_golden_sample()
    insight_depth_requires_auditable_three_chain_output()
    decision_lesson_pool_requires_two_independent_batches()
    decision_quality_rejects_data_display_without_project_choices()
    print("regression validation passed")
