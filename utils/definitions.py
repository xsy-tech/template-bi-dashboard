"""Definitions behind the certified metrics and charts of the Nimbus BI demo.

Cards show them in their "What's measured" and "SQL query" menu items, and
section headers show the section's query in a popover. The SQL describes the
warehouse model the synthetic data in ``utils/data.py`` stands in for.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Definition:
    title: str
    measures: str
    sql: str
    owner: str = "收入运营团队"
    refresh: str = "每小时"


DEFINITIONS = {
    "revenue": Definition(
        "收入指标",
        "活跃订阅的经常性收入、留存和流失情况。",
        """\
SELECT month,
       SUM(mrr) * 12 AS arr,
       SUM(mrr) - LAG(SUM(mrr)) OVER (ORDER BY month) AS net_new_mrr
FROM revenue.mrr_monthly
WHERE region IN (:regions) AND plan IN (:plans)
GROUP BY month
ORDER BY month""",
    ),
    "arr": Definition(
        "年度经常性收入",
        "所有活跃订阅的月度经常性收入乘以 12。",
        """\
SELECT month, SUM(mrr) * 12 AS arr
FROM revenue.mrr_monthly
GROUP BY month""",
    ),
    "net_new_mrr": Definition(
        "净新增 MRR",
        "当月新增与扩容带来的 MRR，减去缩减和流失造成的 MRR 损失。",
        """\
SELECT month, SUM(mrr) - LAG(SUM(mrr)) OVER (ORDER BY month) AS net_new_mrr
FROM revenue.mrr_monthly
GROUP BY month""",
    ),
    "nrr": Definition(
        "净收入留存率",
        "12 个月前活跃的客户当前贡献的 MRR，除以这些客户 12 个月前的 MRR。",
        """\
SELECT cur.month, SUM(cur.mrr) / SUM(prev.mrr) AS nrr
FROM revenue.mrr_monthly AS cur
JOIN revenue.mrr_monthly AS prev
  ON prev.account_id = cur.account_id
 AND prev.month = DATEADD(month, -12, cur.month)
WHERE prev.mrr > 0
GROUP BY cur.month""",
    ),
    "gross_churn": Definition(
        "月度总流失率",
        "流失和缩减造成的 MRR 损失占上月 MRR 的比例。",
        """\
SELECT month, SUM(churned_mrr + contraction_mrr) / SUM(prev_mrr) AS gross_churn
FROM revenue.mrr_movements
GROUP BY month""",
    ),
    "mrr_by_plan": Definition(
        "各套餐的 MRR",
        "按套餐汇总活跃订阅的月度经常性收入，按各套餐近六个月的平均增长率预测未来收入。",
        """\
SELECT month, plan, SUM(mrr) AS mrr
FROM revenue.mrr_monthly
WHERE region IN (:regions)
GROUP BY month, plan
ORDER BY month""",
    ),
    "mrr_bridge": Definition(
        "MRR 变动",
        "拆解期初至期末的 MRR 变动，包括新增客户、扩容、缩减和流失。",
        """\
SELECT movement, SUM(mrr_change) AS mrr_change
FROM revenue.mrr_movements
WHERE month BETWEEN :period_start AND :period_end
GROUP BY movement""",
    ),
    "usage": Definition(
        "产品会话",
        "按星期和 UTC 小时统计登录后的产品会话量。",
        """\
SELECT DAYOFWEEK(started_at) AS weekday,
       HOUR(started_at) AS hour,
       COUNT(*) AS sessions
FROM product.sessions
WHERE region IN (:regions)
GROUP BY weekday, hour""",
        owner="产品分析团队",
    ),
    "industry_mix": Definition(
        "各行业收入",
        "按行业汇总活跃客户当前的 MRR。",
        """\
SELECT industry, SUM(mrr) AS mrr
FROM revenue.accounts
WHERE mrr > 0
GROUP BY industry""",
    ),
    "accounts": Definition(
        "客户档案",
        "各客户的套餐、MRR、健康评分和续约日期。",
        """\
SELECT account_id, name, plan, region, industry, mrr, seats,
       health_score, status, owner, renewal_date
FROM revenue.accounts
WHERE region IN (:regions) AND plan IN (:plans)""",
        owner="客户成功团队",
    ),
    "health_scatter": Definition(
        "健康度与收入",
        "对比各客户的健康评分和当前 MRR。评分为 0 至 100，依据产品使用、支持工单和 NPS。",
        """\
SELECT account_id, health_score, mrr, seats, plan
FROM revenue.accounts
WHERE mrr > 0""",
        owner="客户成功团队",
        refresh="每日",
    ),
    "pipeline": Definition(
        "销售管道指标",
        "CRM 中进行中及已关闭的销售机会。",
        """\
SELECT stage, COUNT(*) AS deals, SUM(amount) AS amount,
       SUM(amount * stage_probability) AS weighted
FROM sales.opportunities
WHERE region IN (:regions) AND plan IN (:plans)
GROUP BY stage""",
        owner="销售运营团队",
        refresh="每 15 分钟",
    ),
    "bookings": Definition(
        "月度签单额",
        "按签单月份汇总赢单金额，并根据本月至今的进度预测全月签单额。",
        """\
SELECT DATE_TRUNC(month, close_date) AS month, SUM(amount) AS bookings
FROM sales.opportunities
WHERE stage = 'Closed won'
GROUP BY month
ORDER BY month""",
        owner="销售运营团队",
        refresh="每 15 分钟",
    ),
    "quota": Definition(
        "季度签单额",
        "对比本季度赢单金额和季度目标。目标为历史季度平均签单额上浮 15%。",
        """\
SELECT SUM(amount) AS bookings
FROM sales.opportunities
WHERE stage = 'Closed won'
  AND close_date >= DATE_TRUNC(quarter, CURRENT_DATE)""",
        owner="销售运营团队",
        refresh="每 15 分钟",
    ),
    "pipeline_flow": Definition(
        "销售机会流向",
        "按线索来源、套餐和结果（已赢单、已丢单或进行中）汇总销售机会金额。",
        """\
SELECT source, plan,
       CASE stage WHEN 'Closed won' THEN 'Won'
                  WHEN 'Closed lost' THEN 'Lost'
                  ELSE 'Open' END AS outcome,
       SUM(amount) AS amount
FROM sales.opportunities
GROUP BY source, plan, outcome""",
        owner="销售运营团队",
        refresh="每 15 分钟",
    ),
    "stage_funnel": Definition(
        "阶段转化",
        "统计到达各销售阶段的机会数量。已丢单的机会按到达方案报价阶段计入。",
        """\
SELECT stage_reached, COUNT(*) AS deals
FROM sales.opportunity_stage_history
GROUP BY stage_reached""",
        owner="销售运营团队",
        refresh="每 15 分钟",
    ),
}
