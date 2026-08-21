"""Deprecated compatibility entry point.

The former script emitted a second, single-product HTML structure. New HTML
must use the canonical product-definition profile and the single production
generator at ``scripts/build_market_history_html.py``. Keeping this shim
prevents old automation from silently producing a non-conforming page.
"""
from __future__ import annotations

import argparse


def main() -> int:
    parser = argparse.ArgumentParser(description="Deprecated HTML generator shim")
    parser.add_argument("--history", help="retained only for command compatibility")
    parser.add_argument("--output", help="retained only for command compatibility")
    parser.parse_args()
    raise SystemExit(
        "build_product_html_test.py 已停用：它会生成第二套 HTML 结构。"
        "请使用 scripts/build_market_history_html.py 生成 MDF-HTML-PRODUCT-DEFINITION-V1。"
    )


if __name__ == "__main__":
    main()
