#!/usr/bin/env python3
"""Structural validation for the shareable Skill and Feishu schema."""
from __future__ import annotations

import importlib.util
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("market_data", ROOT / "scripts" / "market_data.py")
MODULE = importlib.util.module_from_spec(SPEC)
assert SPEC and SPEC.loader
SPEC.loader.exec_module(MODULE)

required = {"T1 类目主表", "T2 类目分析批次表", "T3 类目年度汇总视图"}
tables = {table["name"]: table for table in MODULE.FEISHU_SCHEMA["tables"]}
missing = required - tables.keys()
assert not missing, f"Missing Base tables: {missing}"
assert tables["T1 类目主表"]["fields"][0]["name"] == "类目唯一ID"
assert tables["T2 类目分析批次表"]["fields"][0]["name"] == "批次唯一ID"
assert tables["T3 类目年度汇总视图"]["fields"][0]["name"] == "年度汇总唯一ID"
for reference in ("merge-contract.md", "pivot-contract.md", "ask-contract.md", "feishu-three-table-model.md"):
    assert (ROOT / "references" / reference).is_file(), reference
print("contract validation passed")
