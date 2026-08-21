"""Thin command-line entrypoint for the canonical market-history report."""
from __future__ import annotations

import argparse
from pathlib import Path

from market_history_analysis import build_report
from market_history_naming import default_html_name


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--market-delivery", required=True)
    parser.add_argument("--market-source", required=True)
    parser.add_argument("--history", required=True)
    parser.add_argument("--layout-summary", required=True)
    parser.add_argument("--history-category-contains", default="", help="只保留我司历史源中商品品类包含该词的记录")
    parser.add_argument("--title", required=True)
    parser.add_argument("--output", default="", help="HTML 输出路径；为空时按具体类目自动命名")
    parser.add_argument("--output-dir", default="", help="未指定 --output 时的输出目录")
    parser.add_argument("--insights", default="", help="仅接受已通过事实一致性校验的 AI 洞察 JSON")
    parser.add_argument("--insight-policy", default="", help="洞察候选信号与 AI 输出边界配置")
    parser.add_argument(
        "--asset-mode",
        choices=("inline", "package"),
        default="inline",
        help="inline: single self-contained HTML; package: sibling CSS/JS assets",
    )
    args = parser.parse_args()
    if not args.output:
        if not args.output_dir:
            parser.error("未指定 --output 时必须提供 --output-dir")
        args.output = str(Path(args.output_dir) / default_html_name(args.history_category_contains, args.title))
    elif Path(args.output).stem.casefold() in {"market-analysis", "market_analysis"} and args.history_category_contains:
        # Generic historical caller names are normalized to the category-aware
        # contract so future runs do not silently overwrite another category.
        args.output = str(Path(args.output).with_name(default_html_name(args.history_category_contains, args.title)))
    return build_report(args)


if __name__ == "__main__":
    raise SystemExit(main())
