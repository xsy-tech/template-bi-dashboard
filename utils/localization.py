"""Chinese display names for dashboard categories with stable source values."""

from pathlib import Path

import streamlit as st

PAGE_TITLES = {"overview": "总览", "accounts": "客户", "pipeline": "销售管道"}

_LABELS = {
    "North America": "北美",
    "EMEA": "欧洲、中东和非洲",
    "APAC": "亚太",
    "LATAM": "拉丁美洲",
    "Enterprise": "企业版",
    "Pro": "专业版",
    "Starter": "入门版",
    "Fintech": "金融科技",
    "Healthcare": "医疗健康",
    "Retail": "零售",
    "Manufacturing": "制造",
    "Media": "媒体",
    "Logistics": "物流",
    "Analytics": "数据分析",
    "Automation": "自动化",
    "AI copilot": "AI 助手",
    "Data sync": "数据同步",
    "Security": "安全",
    "Healthy": "健康",
    "Needs attention": "需关注",
    "At risk": "有流失风险",
    "Churned": "已流失",
    "Prospecting": "线索开发",
    "Discovery": "需求确认",
    "Proposal": "方案报价",
    "Negotiation": "商务谈判",
    "Closed won": "已赢单",
    "Closed lost": "已丢单",
    "Inbound": "主动咨询",
    "Outbound": "主动拓客",
    "Partner": "合作伙伴",
    "Events": "活动",
    "Mon": "周一",
    "Tue": "周二",
    "Wed": "周三",
    "Thu": "周四",
    "Fri": "周五",
    "Sat": "周六",
    "Sun": "周日",
}


def display_label(value: str) -> str:
    return _LABELS.get(value, value)


def localize_controls() -> None:
    """Mount the Chinese labels for controls owned by the frontend libraries."""
    script = Path(__file__).resolve().parent.parent / "static" / "zh-cn.js"
    component = st.components.v2.component(
        "dashboard_zh_cn", js=script.read_text(encoding="utf-8")
    )
    component(key="dashboard_zh_cn")
