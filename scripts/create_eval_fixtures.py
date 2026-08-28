#!/usr/bin/env python3
"""Create synthetic, non-business fixtures outside Git for skill evaluations."""

from __future__ import annotations

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "tests"))

from docx_factory import make_docx  # noqa: E402


def main() -> int:
    output = PROJECT_ROOT / ".eval-fixtures"
    output.mkdir(parents=True, exist_ok=True)
    make_docx(
        output / "private-template.docx",
        ["管理人简介", "公司介绍", "策略介绍", "产品介绍", "Q&A"],
        ["模板示例正文，生成时必须替换。"],
    )
    make_docx(
        output / "public-template.docx",
        ["投资框架", "市场观点", "Q&A"],
        ["模板示例正文，生成时必须替换。"],
    )
    (output / "private-transcript.md").write_text(
        """# 虚构私募访谈逐字稿

发言人A 00:00
我们是星河示例私募基金管理有限公司，团队共有8人，其中投研5人。我们的核心策略是市场中性策略，目标是降低组合对单一方向行情的依赖。

发言人A 00:28
产品示例一号成立于2024年1月，策略容量需要结合流动性和成交成本动态评估。过去业绩不代表未来表现。

主持人 00:52
嗯嗯，好的。下面进入提问。

主持人 01:00
第一个问题，组合遇到单日大幅波动时如何控制风险？

发言人A 01:07
我们会先检查因子暴露和成交拥挤度，再降低超出预算的风险敞口；若流动性恶化，会延长调整周期，避免集中交易。
""",
        encoding="utf-8",
    )
    (output / "public-transcript.md").write_text(
        """# 虚构公募路演逐字稿

基金经理 00:00
我的投资框架分为行业景气、公司竞争力和估值三个层次。行业景气决定研究优先级，但不会单独决定买卖。

基金经理 00:31
当前市场观点是结构性机会多于指数性机会。组合会控制单一行业集中度，并根据基本面变化调整持仓。

访谈者 00:55
OK。请问估值上升但盈利预测没有变化时如何处理？

基金经理 01:04
我会重新比较预期回报与风险预算；如果安全边际明显下降，会逐步降低仓位，而不是等待价格回到原点。
""",
        encoding="utf-8",
    )
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
