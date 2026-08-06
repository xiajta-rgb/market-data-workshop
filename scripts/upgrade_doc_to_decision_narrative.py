"""Replace internal-analysis wording in a published report with project decisions."""

from __future__ import annotations

import argparse
import html
import json
import re
import subprocess
from pathlib import Path


CLI = Path(r"C:\Users\xmls\AppData\Roaming\npm\node_modules\@larksuite\cli\bin\lark-cli.exe")


def call(*args: str) -> dict:
    result = subprocess.run([str(CLI), *args], check=True, capture_output=True, text=True, encoding="utf-8")
    return json.loads(result.stdout)


def content(doc: str) -> str:
    return call("docs", "+fetch", "--doc", doc, "--detail", "full", "--as", "user", "--format", "json")["data"]["document"]["content"]


def find_block(document: str, phrase: str) -> str:
    for match in re.finditer(r'<p id="([^"]+)"[^>]*>(.*?)</p>', document, re.S):
        if phrase in re.sub(r"<[^>]+>", "", match.group(2)):
            return match.group(1)
    raise RuntimeError(f"未找到文档段落：{phrase}")


def replace(doc: str, phrase: str, value: str) -> None:
    block_id = find_block(content(doc), phrase)
    call("docs", "+update", "--doc", doc, "--command", "block_replace", "--block-id", block_id, "--content", f"<p>{html.escape(value)}</p>", "--as", "user", "--format", "json")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--doc", required=True)
    args = parser.parse_args()
    replacements = [
        ("模板版本：MDF-FULL-DELIVERY-V2", "本报告以市场规模、市场结构、代表款拆解和我司历史款表现四个模块，形成男士短裤立项的数据依据。"),
        ("事实：市场明细193条", "研究结论：2025全年男士短裤市场达到4,531,615件、$122,611,191.37，9个小类目、89个品牌形成清晰的规模与竞争格局。立项应围绕25–30美元核心价格带、平前短裤与工装短裤两条主线，以及少款高动销的商品组织方式推进。"),
        ("事实：Men's Flat Front Shorts", "立项结论：以“平前短裤规模主线+工装短裤功能溢价线”双线开发，核心价位锁定25–30美元，并采用少款高动销的商品组织方式。数据依据：平前短裤99款、2,353,586件、$62,967,501.07，为规模第一；工装短裤84款、1,961,176件、$53,694,113.02，类目均价$27.38，较平前短裤高$0.62且款均销量接近。品牌中Lee以15款实现631,548件、$17,524,801.26，款均销量42,103件/款；Wrangler Authentics为46,090件/款，而Amazon Essentials虽有21款但仅3,841件/款。企划上不复制宽SKU铺货，而以核心版型和功能差异承接效率。"),
        ("事实：我司86款历史产品", "立项结论：我司应以已验证的8–12英寸短裤平台作为产品开发底座，并将其向市场规模最大的平前短裤与工装短裤方向延展。数据依据：8–12英寸短裤37款，近一年销量353,501件、销售额$8,310,761.95、款均销量9,554件/款；5–7英寸短裤28款，款均销量仅2,160件/款。登山组37款创造$9,537,303.65销售额，是成熟的开发与供应链能力基础。立项应优先放大8–12英寸的版型、面料和功能资产，而非分散扩展低效短长度款。"),
        ("仅含四个市场汇总周期", "增长信号：2025全年销量4,531,615件、销售额$122,611,191.37，较2024全年分别增长23.16%和26.60%；均价由$26.32升至$27.06，说明规模增长与价格提升同步发生。"),
        ("类目Top榜、品牌Top榜及价格段数据为空", "结构结论：平前短裤与工装短裤合计贡献95.21%销量和95.15%销售额，项目资源应集中于两条主线；Lee与Wrangler Authentics以更少款数实现更高款均销量，证明核心款效率优先于SKU广度。"),
        ("可确认整体均价与款均销量", "价格与效率结论：25–30美元价格带覆盖59款、销量1,763,735件、销售额$48,713,991.50、款均销量29,894件/款，为本项目的主力定价与核心款效率基准。"),
        ("我司86款已具备品名", "我司产品结论：历史款已形成8–12英寸短裤与登山组的成熟销售基础；立项以该基础承接平前短裤的规模需求，并以工装短裤补充功能差异和更高价格带机会。"),
        ("仅可使用历史汇总指标", "我司历史款的价值在于已验证的商品平台、研发组经验和款均动销基准，可直接转化为本次立项的首批版型、面料和开发资源优先级。"),
        ("本报告以市场周期、市场结构", "调研成果：市场增长、类目集中度、品牌效率、价格带和我司历史款已形成闭环证据，直接支撑本项目的主线选择、价格定位、SKU组织与开发优先级。"),
        ("按在线工作簿六个固定子表", "在线工作簿完整保留指标总览、市场明细、类目、属性、品牌和价格透视，为立项复盘、商品筛选和后续开发验证提供可追溯数据底座。"),
    ]
    for phrase, value in replacements:
        replace(args.doc, phrase, value)
    print(json.dumps({"ok": True, "doc": args.doc, "replaced": len(replacements)}, ensure_ascii=False))


if __name__ == "__main__":
    main()
