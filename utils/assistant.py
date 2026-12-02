"""Ask AI: a simulated assistant in a side drawer that answers from the dashboard's data.

No model is called. Each question maps to an analysis that runs on the same
cached data and toolbar filters as the cards, so the assistant's numbers match
what's on screen. Like a real agent, it shows its steps (a compact "Thought for
N seconds" toggle over a step timeline), streams its answer, and asks for
feedback. To use a model, build ``Answer`` objects from its tool calls and
stream its text instead of ``Answer.text``.
"""

from __future__ import annotations

import re
import time
import uuid
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field
from datetime import date, timedelta
from pathlib import Path
from typing import Any

import pandas as pd

import streamlit as st
from utils import charts, data
from utils.definitions import DEFINITIONS
from utils.formatting import money_md
from utils.localization import PAGE_TITLES, display_label

AVATAR = str(Path(__file__).parent.parent / "static" / "icon.svg")
STEP_PAUSE_S = 0.55
WORD_PAUSE_S = 0.018


@dataclass
class Step:
    label: str  # When it's done
    running: str  # While it runs
    seconds: float  # How long it takes in the demo's story
    detail: str = ""
    code: str | None = None


@dataclass
class Answer:
    text: str
    steps: list[Step]
    chart: dict[str, Any] | None = None
    chart_alt: str = ""
    table: pd.DataFrame | None = None
    followups: list[str] = field(default_factory=list)

    @property
    def thinking_seconds(self) -> int:
        return max(1, round(sum(step.seconds for step in self.steps)))


QUESTIONS = {
    "summary": "总结当前视图的收入表现",
    "mrr_change": "哪些因素推动了 MRR 变动？",
    "plans": "哪个套餐增长最快？",
    "at_risk": "哪些客户有流失风险？",
    "industry": "哪些行业贡献的收入最多？",
    "usage": "客户在哪些时段最活跃？",
    "pipeline": "销售管道表现如何？",
}

# The questions suggested for each place the drawer opens from, best first.
CONTEXTS = {
    "overview": ["summary", "mrr_change", "plans", "industry"],
    "accounts": ["at_risk", "industry", "plans"],
    "pipeline": ["pipeline", "summary"],
    "mrr_by_plan": ["plans", "summary"],
    "mrr_bridge": ["mrr_change", "plans"],
    "usage": ["usage", "summary"],
    "industry_mix": ["industry", "at_risk"],
    "health_scatter": ["at_risk", "industry"],
    "bookings": ["pipeline", "summary"],
    "quota": ["pipeline", "summary"],
    "pipeline_flow": ["pipeline"],
    "stage_funnel": ["pipeline"],
}

ROUTES = [
    ("pipeline", r"销售管道|销售机会|商机|签单|配额|赢单率|加权预测|pipeline|deal|booking|quota|win rate|weighted|opportunit"),
    ("at_risk", r"流失风险|风险客户|续约|健康度|risk|health|renewal|save|retain"),
    ("usage", r"活跃|使用时段|会话|usage|session|active|hour|busiest|when"),
    ("industry", r"行业|industr|vertical|sector"),
    ("plans", r"套餐|企业版|专业版|入门版|增长最快|plan|enterprise|starter|\bpro\b|tier|fastest"),
    ("mrr_change", r"变动|变化|驱动|因素|扩容|缩减|流失|why|drove|driver|bridge|expan|contract|churn|change|move"),
    ("summary", r"总览|总结|概览|收入|留存|summar|overview|recap|how are we|kpi|arr|nrr|revenue"),
]


def route(question: str) -> str:
    lowered = question.lower()
    return next(
        (intent for intent, pattern in ROUTES if re.search(pattern, lowered)), "help"
    )


def pct(value: float) -> str:
    return f"{value:+.1%}".replace("-", "−")


# Analyses --------------------------------------------------------------------


def _book() -> tuple[data.Filters, pd.DataFrame, pd.DataFrame]:
    filters = data.current_filters()
    accounts, history = data.load_book()
    return filters, data.filter_accounts(accounts, filters), history


def _query_step(definition: str, filters: data.Filters, what: str) -> Step:
    return Step(
        f"按当前筛选条件查询了{what}",
        f"正在查询{what}",
        1.6,
        filters.describe(),
        code=DEFINITIONS[definition].sql,
    )


def _definition_step(definition: str) -> Step:
    return Step(
        "读取了已认证的指标口径",
        "正在读取指标口径",
        0.9,
        f"**{DEFINITIONS[definition].title}:** {DEFINITIONS[definition].measures}",
    )


def summary() -> Answer:
    filters, accounts, history = _book()
    kpis = data.monthly_kpis(history, accounts.index, filters.months)
    movements = data.mrr_movements(history, accounts.index, filters.months)
    arr_first, arr_last = kpis["arr"].iloc[0], kpis["arr"].iloc[-1]
    net_new = kpis["net_new_mrr"].iloc[-1]
    net_new_average = kpis["net_new_mrr"].iloc[1:-1].mean()
    churn_last, churn_average = (
        kpis["gross_churn"].iloc[-1],
        kpis["gross_churn"].iloc[1:].mean(),
    )
    drivers = {
        "新增客户": movements["new"],
        "扩容": movements["expansion"],
    }
    driver = max(drivers, key=drivers.get)
    text = (
        f"**ARR 为 {money_md(arr_last)}，最近 {filters.months} 个月变动 "
        f"{pct(arr_last / arr_first - 1)}。** 上月净新增 MRR 为 {money_md(net_new)}，"
        f"{'不低于' if net_new >= net_new_average else '低于'}期间平均值 "
        f"{money_md(net_new_average)}。\n\n"
        f"- **留存** · 净收入留存率为 {kpis['nrr'].iloc[-1]:.1f}%。\n"
        f"- **流失** · 月度总流失率为 {churn_last:.1f}%，期间平均为 {churn_average:.1f}%。\n"
        f"- **增长** · 主要来自{driver}，期间共贡献 {money_md(drivers[driver])} 的 MRR。\n\n"
        "以上数据与指标卡使用相同的口径。"
    )
    return Answer(
        text,
        [
            _definition_step("revenue"),
            _query_step("revenue", filters, "月度经常性收入"),
            Step(
                "对比了上月和所选期间",
                "正在对比上月和所选期间",
                1.1,
                f"{len(accounts)} 个客户 · {filters.months + 1} 个月",
            ),
        ],
        followups=[QUESTIONS["mrr_change"], QUESTIONS["at_risk"]],
    )


def mrr_change() -> Answer:
    filters, accounts, history = _book()
    m = data.mrr_movements(history, accounts.index, filters.months)
    gained, lost = m["new"] + m["expansion"], m["contraction"] + m["churn"]
    biggest = max(
        ("扩容", m["expansion"]), ("新增客户", m["new"]), key=lambda x: x[1]
    )
    text = (
        f"**最近 {filters.months} 个月，MRR 从 {money_md(m['start'])} 变为 "
        f"{money_md(m['end'])}**，变动 {pct(m['end'] / m['start'] - 1)}。"
        f"主要增长来源为{biggest[0]}，贡献 {money_md(biggest[1])}。\n\n"
        f"- **增加 {money_md(gained)}** · 新增客户贡献 {money_md(m['new'])}，"
        f"扩容贡献 {money_md(m['expansion'])}。\n"
        f"- **减少 {money_md(lost)}** · 缩减减少 {money_md(m['contraction'])}，"
        f"流失减少 {money_md(m['churn'])}。\n\n"
        f"每损失 1 美元，对应新增 {money_md(gained / max(lost, 1))}。"
    )
    return Answer(
        text,
        [
            _definition_step("mrr_bridge"),
            _query_step("mrr_bridge", filters, "MRR 变动"),
            Step(
                "拆解了 MRR 变动",
                "正在拆解 MRR 变动",
                1.0,
                "按客户计算新增、扩容、缩减和流失。",
            ),
        ],
        chart=charts.mrr_bridge(m),
        chart_alt="从期初到期末的 MRR 变动",
        followups=[QUESTIONS["plans"], QUESTIONS["at_risk"]],
    )


def plans() -> Answer:
    filters, _, history = _book()
    accounts, _ = data.load_book()
    regional = accounts[accounts["region"].isin(filters.regions)]
    monthly = data.mrr_by_plan(history, regional, filters.months)[list(filters.plans)]
    growth = monthly.iloc[-1] / monthly.iloc[0].replace(0, float("nan")) - 1
    share = monthly.iloc[-1] / monthly.iloc[-1].sum()
    fastest = growth.astype(float).idxmax()
    forecast = data.mrr_forecast(monthly).iloc[-1][fastest]
    table = pd.DataFrame(
        {
            "plan": monthly.columns.map(display_label),
            "MRR now": monthly.iloc[-1].values,
            "Growth": growth.astype(float).values,
            "Share": share.values,
        }
    ).sort_values("Growth", ascending=False)
    text = (
        f"**{display_label(fastest)}增长最快，近 {filters.months} 个月变动 "
        f"{float(growth[fastest]):.1%}，当前 MRR 为 {money_md(monthly.iloc[-1][fastest])}。** "
        f"按近期增速预计 3 个月后达到 {money_md(forecast)}。\n\n"
        + "\n".join(
            f"- **{row.plan}** · 变动 {pct(row.Growth)}，占当前 MRR 的 {row.Share:.0%}"
            for row in table.itertuples()
        )
    )
    return Answer(
        text,
        [
            _definition_step("mrr_by_plan"),
            _query_step("mrr_by_plan", filters, "各套餐的 MRR"),
            Step(
                "按近期增长率预测了各套餐的 MRR",
                "正在预测各套餐的 MRR",
                1.0,
                "按近 6 个月的平均月增长率预测未来 3 个月。",
            ),
        ],
        table=table,
        followups=[QUESTIONS["mrr_change"], QUESTIONS["industry"]],
    )


def at_risk() -> Answer:
    filters, accounts, _ = _book()
    active = accounts[accounts["mrr"] > 0]
    risky = active[active["status"] == "At risk"].sort_values("mrr", ascending=False)
    soon = risky[
        pd.to_datetime(risky["renewal_date"])
        <= pd.Timestamp(date.today() + timedelta(days=90))
    ]
    if risky.empty:
        text = "**当前筛选范围内没有流失风险客户。**"
    else:
        top = risky.iloc[0]
        text = (
            f"**{len(risky)} 个客户有流失风险，涉及 {money_md(risky['mrr'].sum())} 的 MRR**，"
            f"占总额的 {risky['mrr'].sum() / active['mrr'].sum():.0%}。"
            f"其中 {len(soon)} 个客户将在未来 90 天内续约。\n\n"
            f"其中 MRR 最高的是 **{top['name']}**，使用{display_label(top['plan'])}，"
            f"MRR 为 {money_md(top['mrr'])}，健康度为 {top['health']}/100。"
            f"负责人为 {top['owner']}，续约日为 {pd.Timestamp(top['renewal_date']):%Y-%m-%d}。"
        )
    table = risky.head(6)[["name", "plan", "mrr", "health", "renewal_date", "owner"]]
    table = table.assign(plan=table["plan"].map(display_label))
    return Answer(
        text,
        [
            _definition_step("health_scatter"),
            _query_step("accounts", filters, "客户档案"),
            Step(
                "查看了即将续约的客户",
                "正在查看即将续约的客户",
                0.9,
                f"未来 90 天内有 {len(soon)} 个风险客户需要续约。",
            ),
        ],
        table=table,
        followups=[QUESTIONS["industry"], QUESTIONS["summary"]],
    )


def industry() -> Answer:
    filters, accounts, _ = _book()
    active = accounts[accounts["mrr"] > 0]
    totals = (
        active.groupby("industry")["mrr"]
        .agg(["sum", "count"])
        .sort_values("sum", ascending=False)
    )
    share = totals["sum"] / totals["sum"].sum()
    average = totals["sum"] / totals["count"]
    first, last = totals.index[0], totals.index[-1]
    text = (
        f"**{display_label(first)}行业贡献最多，MRR 为 {money_md(totals.loc[first, 'sum'])}，"
        f"占总额的 {share[first]:.0%}**，来自 {totals.loc[first, 'count']} 个客户。"
        f"{display_label(last)}行业占比最低，为 {share[last]:.0%}。\n\n"
        f"{display_label(average.idxmax())}行业的客户平均 MRR 最高，为 {money_md(average.max())}。"
    )
    return Answer(
        text,
        [
            _definition_step("industry_mix"),
            _query_step("industry_mix", filters, "各行业的 MRR"),
        ],
        chart=charts.industry_mix(totals["sum"].reindex(data.INDUSTRIES, fill_value=0)),
        chart_alt="各行业 MRR 占比",
        followups=[QUESTIONS["at_risk"], QUESTIONS["plans"]],
    )


def usage() -> Answer:
    filters = data.current_filters()
    matrix = data.usage_matrix(data.load_usage(), filters.regions)
    day, hour = matrix.stack().idxmax()
    weekday_share = (
        matrix.loc[data.WEEKDAYS[:5]].to_numpy().sum() / matrix.to_numpy().sum()
    )
    quietest = matrix.sum(axis=1).idxmin()
    text = (
        f"**客户在{display_label(day)} {hour:02d}:00 UTC 最活跃。** "
        f"工作日会话量占 {weekday_share:.0%}，{display_label(quietest)}会话量最少。\n\n"
        f"按这一使用规律，{display_label(quietest)}适合安排维护，"
        f"{display_label(day)}适合发布需要客户关注的更新。"
    )
    return Answer(
        text,
        [
            _definition_step("usage"),
            _query_step("usage", filters, "产品会话"),
        ],
        followups=[QUESTIONS["summary"]],
    )


def pipeline() -> Answer:
    filters = data.current_filters()
    deals = data.with_deal_metrics(
        data.filter_deals(data.apply_deal_overrides(data.load_deals()), filters)
    )
    open_deals = deals[deals["stage"].isin(data.OPEN_STAGES)]
    closed = deals[deals["stage"].isin(["Closed won", "Closed lost"])]
    win_rate = (closed["stage"] == "Closed won").mean() if len(closed) else 0
    if open_deals.empty:
        return Answer(
            "**当前筛选范围内没有进行中的销售机会。** 可放宽筛选条件查看。",
            [],
        )
    by_stage = (
        open_deals.groupby("stage")["amount"]
        .sum()
        .reindex(data.OPEN_STAGES, fill_value=0)
    )
    largest = open_deals.sort_values("amount", ascending=False).iloc[0]
    text = (
        f"**{len(open_deals)} 个进行中的销售机会总额为 {money_md(open_deals['amount'].sum())}，"
        f"加权预测金额为 {money_md(open_deals['weighted'].sum())}。** "
        f"已关闭机会的赢单率为 {win_rate:.0%}。\n\n"
        f"- **金额最高的阶段** · {display_label(by_stage.idxmax())}，{money_md(by_stage.max())}。\n"
        f"- **商务谈判阶段** · {money_md(by_stage['Negotiation'])}。\n"
        f"- **金额最高的进行中机会** · {largest['account']}，金额 {money_md(largest['amount'])}，"
        f"处于{display_label(largest['stage'])}阶段，负责人为 {largest['owner']}。"
    )
    return Answer(
        text,
        [
            _definition_step("pipeline"),
            _query_step("pipeline", filters, "进行中和已关闭的销售机会"),
            Step(
                "按销售阶段加权计算了各机会的金额",
                "正在按销售阶段加权计算机会金额",
                0.9,
                " · ".join(
                    f"{display_label(s)} {p:.0%}"
                    for s, p in data.STAGE_PROBABILITY.items()
                    if s in data.OPEN_STAGES
                ),
            ),
        ],
        followups=[QUESTIONS["summary"]],
    )


def help_answer(context: str) -> Answer:
    return Answer(
        "演示助手提供预设的数据分析。可选择下方的问题，答案会按当前筛选条件计算。",
        [],
        followups=[QUESTIONS[i] for i in CONTEXTS.get(context, CONTEXTS["overview"])],
    )


ANALYSES: dict[str, Callable[[], Answer]] = {
    "summary": summary,
    "mrr_change": mrr_change,
    "plans": plans,
    "at_risk": at_risk,
    "industry": industry,
    "usage": usage,
    "pipeline": pipeline,
}


def answer(question: str, context: str) -> Answer:
    intent = route(question)
    return ANALYSES[intent]() if intent in ANALYSES else help_answer(context)


# The drawer ------------------------------------------------------------------


def _title(context: str) -> str:
    return DEFINITIONS[context].title if context in DEFINITIONS else PAGE_TITLES.get(context, context)


def _words(text: str) -> Iterator[str]:
    for token in re.findall(r"\s*(?:[\u3400-\u9fff]{1,6}|[^\s\u3400-\u9fff]+)|\s+$", text):
        time.sleep(WORD_PAUSE_S)
        yield token


TABLE_COLUMNS = {
    "name": st.column_config.TextColumn("客户"),
    "plan": st.column_config.TextColumn("套餐"),
    "mrr": st.column_config.NumberColumn("MRR", format="$%,d"),
    "health": st.column_config.ProgressColumn(
        "健康度", min_value=0, max_value=100, format="%d", color="auto", width="small"
    ),
    "renewal_date": st.column_config.DateColumn("续约日期", format="MM-DD"),
    "owner": st.column_config.TextColumn("负责人"),
    "MRR now": st.column_config.NumberColumn("当前 MRR", format="$%,d"),
    "Growth": st.column_config.NumberColumn("增长率", format="percent"),
    "Share": st.column_config.NumberColumn("占比", format="percent"),
}


def _steps(reply: Answer, *, live: bool) -> None:
    if not reply.steps:
        return
    done = f"分析用时 {reply.thinking_seconds} 秒"
    if not live:
        with st.status(done, type="compact", state="complete"):
            for step in reply.steps:
                with st.status(step.label, type="step", state="complete"):
                    _step_details(step)
        return
    with st.status(":shimmer[正在分析]", type="compact", expanded=True) as thinking:
        for step in reply.steps:
            with st.status(
                f":shimmer[{step.running}]", type="step", expanded=True
            ) as status:
                time.sleep(STEP_PAUSE_S)
                _step_details(step)
                status.update(label=step.label, state="complete")
        thinking.update(label=done, state="complete", expanded=False)


def _step_details(step: Step) -> None:
    if step.detail:
        st.caption(step.detail)
    if step.code:
        st.code(step.code, language="sql", wrap_lines=True)


def _extras(reply: Answer) -> None:
    if reply.chart is not None:
        st.echarts_chart(reply.chart, height=240, alt=reply.chart_alt)
    if reply.table is not None:
        st.dataframe(reply.table, hide_index=True, column_config=TABLE_COLUMNS)


def _feedback(message_id: str) -> None:
    if st.session_state.get(f"ai_feedback_{message_id}") is not None:
        st.toast("感谢反馈。", icon=":material/check:")


def _render(message: dict[str, Any]) -> None:
    if message["role"] == "user":
        with st.chat_message("user"):
            st.markdown(message["text"])
        return
    reply: Answer = message["answer"]
    with st.chat_message("assistant", avatar=AVATAR):
        _steps(reply, live=False)
        st.markdown(reply.text)
        _extras(reply)
        if reply.steps:
            st.feedback(
                "thumbs",
                key=f"ai_feedback_{message['id']}",
                on_change=_feedback,
                args=(message["id"],),
            )


@st.dialog("问 AI", position="right", width=560, icon=":material/auto_awesome:")
def ask_ai_drawer(context: str) -> None:
    """A chat about one card or page, with the toolbar filters as its scope."""
    filters = data.current_filters()
    chats: dict[str, list[dict[str, Any]]] = st.session_state.setdefault("ai_chats", {})
    messages = chats.setdefault(context, [])

    with st.container(horizontal=True, gap="small"):
        st.badge(_title(context), icon=":material/dashboard:", color="primary")
        st.badge(filters.describe(), icon=":material/filter_alt:", color="gray")

    if not messages:
        st.markdown(
            f"可以询问**{_title(context)}**相关的数据。答案使用已认证的指标和当前筛选条件。"
        )
    for message in messages:
        _render(message)

    if not messages:
        options = [QUESTIONS[i] for i in CONTEXTS.get(context, CONTEXTS["overview"])]
    else:
        last = messages[-1]
        options = last["answer"].followups if last["role"] == "assistant" else []

    # The pills sit in a container inside an ``st.empty`` slot. While an answer
    # runs, the slot stays empty, which removes the pills right away instead of
    # leaving them faded on screen until the answer finishes streaming. A pick
    # is read from Session State before the pills would render.
    live = st.container()
    slot = st.empty()
    typed = st.chat_input(
        "询问当前视图的数据",
        key=f"ai_input_{context}",
        submit_mode="disable",
    )
    pills_key = f"ai_pills_{context}_{len(messages)}"
    question = typed or st.session_state.get(pills_key)
    if not question:
        if options:
            with slot.container():
                st.pills(
                    "建议问题", options, label_visibility="collapsed", key=pills_key
                )
        return

    with live:
        with st.chat_message("user"):
            st.markdown(question)
        reply = answer(question, context)
        message_id = uuid.uuid4().hex[:8]
        with st.chat_message("assistant", avatar=AVATAR):
            _steps(reply, live=True)
            st.write_stream(_words(reply.text), cursor=":primary[▍]")
            _extras(reply)
    messages.extend(
        [
            {"role": "user", "text": question},
            {"role": "assistant", "id": message_id, "answer": reply},
        ]
    )
    st.rerun(scope="fragment")
