"""Pipeline: bookings, quota, pipeline shape, and a deals table to act on.

The owner chart filters the deals table, and closing a deal changes every
card, so the page shares one load instead of running independent fragments.
It paints its layout first: it draws every card's frame, header, and skeleton,
then loads the deals inside the KPI row's skeleton (whose spinner text labels
it) and fills the other cards.
"""

from datetime import date

import pandas as pd
from streamlit_pivot import st_pivot_table
from utils import charts, data
from utils.components import STAGE_COLORS, card_header, card_menu, section_header
from utils.localization import display_label
from utils.formatting import money

import streamlit as st

# Each skeleton has the height of the content that replaces it.
KPI_HEIGHT = 112
CHART_HEIGHT = 300
DEALS_HEIGHT = 380
WON_ACTION = ":material/check_circle: 标记为赢单"
LOST_ACTION = ":material/cancel: 标记为丢单"
PIVOT_FIELDS = {
    "account": "客户",
    "stage": "销售阶段",
    "owner": "负责人",
    "source": "线索来源",
    "plan": "套餐",
    "region": "地区",
    "created": "创建日期",
    "close_date": "预计结单日期",
    "amount": "金额",
    "weighted": "加权金额",
    "probability": "赢单概率",
}

st.session_state.setdefault("deal_overrides", {})

filters = data.current_filters()


def handle_deal_action(table: pd.DataFrame) -> None:
    click = st.session_state.deal_click
    deal_id = table.index[click.row]
    stage = "Closed won" if click.label == WON_ACTION else "Closed lost"
    st.session_state.deal_overrides[deal_id] = stage
    account = table.at[deal_id, "account"]
    st.toast(
        f"{account} 已标记为**{display_label(stage)}**",
        icon=":material/celebration:" if stage == "Closed won" else ":material/cancel:",
    )


def reset_deals() -> None:
    st.session_state.deal_overrides = {}


@st.dialog("销售机会数据透视", width="large", icon=":material/pivot_table_chart:")
def explore_deals(deals: pd.DataFrame) -> None:
    hint = (
        "开启**显示已关闭**可纳入已赢单和已丢单的机会。"
        if deals["stage"].isin(data.OPEN_STAGES).all()
        else ""
    )
    st.caption(
        f"表中共有 {len(deals)} 个销售机会。{hint}"
        "点击单元格查看对应的销售机会。"
    )
    # A named index would show up as an extra pivot field, so drop it.
    source = deals[list(PIVOT_FIELDS)].copy()
    for column in ("stage", "source", "plan", "region"):
        source[column] = source[column].map(display_label)
    source = source.rename(columns=PIVOT_FIELDS)
    st_pivot_table(
        source.reset_index(drop=True),
        key="deals_pivot",
        rows=["负责人"],
        columns=["销售阶段"],
        values=["金额", "加权金额"],
        number_format={
            "金额": "$,.0f",
            "加权金额": "$,.0f",
            "赢单概率": ".0%",
        },
        row_sort={"by": "value", "direction": "desc", "value_field": "加权金额"},
        sorters={
            "销售阶段": list(map(display_label, data.STAGES)),
            "套餐": list(map(display_label, data.PLANS)),
        },
        filter_fields=["线索来源", "套餐", "地区"],
        conditional_formatting=[
            {"type": "data_bars", "apply_to": ["加权金额"], "fill": "gradient"}
        ],
        export_filename="nimbus_deals",
        max_height=520,
    )


actions = section_header(
    "销售管道概况",
    help="来自 CRM 的销售机会，每 15 分钟更新。",
    sql="pipeline",
)
if st.session_state.deal_overrides:
    actions.button(
        f"撤销 {len(st.session_state.deal_overrides)} 项更改",
        icon=":material/undo:",
        type="tertiary",
        on_click=reset_deals,
    )

# Layout first: draw every card's frame, header, and skeleton before loading.
kpi_row = st.container()

bookings_col, quota_col = st.columns([3, 2])
with bookings_col.container(border=True, height="stretch"):
    controls = card_header(
        "月度签单额",
        "按月汇总赢单金额，并按本月至今的进度预测全月签单额。",
        certified=True,
    )
    card_menu(controls, "bookings")
    bookings_slot = st.skeleton(height=CHART_HEIGHT)
with quota_col.container(border=True, height="stretch"):
    controls = card_header(
        "季度签单额",
        "本季度赢单金额与季度目标对比",
        certified=True,
    )
    card_menu(controls, "quota")
    quota_slot = st.skeleton(height=CHART_HEIGHT)

flow_col, funnel_col = st.columns([3, 2])
with flow_col.container(border=True, height="stretch"):
    controls = card_header(
        "销售机会流向",
        "按线索来源、套餐和结果展示机会金额",
        certified=True,
    )
    card_menu(controls, "pipeline_flow")
    flow_slot = st.skeleton(height=CHART_HEIGHT)
with funnel_col.container(border=True, height="stretch"):
    controls = card_header(
        "阶段转化", "到达各销售阶段的机会数量", certified=True
    )
    card_menu(controls, "stage_funnel")
    funnel_slot = st.skeleton(height=CHART_HEIGHT)

owner_col, deals_col = st.columns([2, 3])
with owner_col.container(border=True, height="stretch"):
    card_header("各负责人进行中的机会金额", "点击条形筛选销售机会")
    owner_slot = st.skeleton(height=DEALS_HEIGHT)
with deals_col.container(border=True, height="stretch"):
    controls = card_header(
        "销售机会", "优先显示进行中的机会。可在行菜单中标记赢单或丢单。"
    )
    open_pivot = controls.button(
        "数据透视",
        icon=":material/pivot_table_chart:",
        help="在数据透视表中分析这些销售机会",
    )
    # Left-aligned so the dataframe's hover toolbar can't cover the toggle.
    with st.container(horizontal=True, vertical_alignment="center"):
        show_closed = st.toggle("显示已关闭", value=False, key="show_closed")
        owner_badge = st.empty()
    deals_slot = st.skeleton(height=DEALS_HEIGHT)

# The KPI row loads the deals inside its skeleton, so the loader's spinner
# text labels it. The other skeletons fill once that load finishes.
with kpi_row, st.skeleton(height=KPI_HEIGHT):
    deals = data.with_deal_metrics(
        data.filter_deals(data.apply_deal_overrides(data.load_deals()), filters)
    )
    open_deals = deals[deals["stage"].isin(data.OPEN_STAGES)]
    closed = deals[deals["stage"].isin(["Closed won", "Closed lost"])]
    won = closed[closed["stage"] == "Closed won"]
    win_rate = len(won) / len(closed) if len(closed) else 0
    cycle = (
        pd.to_datetime(won["close_date"]) - pd.to_datetime(won["created"])
    ).dt.days.mean()
    kpi = {
        "delta_color": "off",
        "delta_arrow": "off",
        "border": True,
        "height": KPI_HEIGHT,
    }
    with st.container(horizontal=True):
        st.metric(
            "进行中机会金额 :green[:material/verified:]",
            money(open_deals["amount"].sum()),
            f"{len(open_deals)} 个销售机会",
            icon=":material/account_tree:",
            **kpi,
        )
        st.metric(
            "加权预测金额 :green[:material/verified:]",
            money(open_deals["weighted"].sum()),
            f"占进行中机会金额的 {open_deals['weighted'].sum() / max(open_deals['amount'].sum(), 1):.0%}",
            icon=":material/query_stats:",
            help="将进行中机会的金额按所在阶段的赢单概率加权。",
            **kpi,
        )
        st.metric(
            "赢单率 :green[:material/verified:]",
            f"{win_rate:.0%}",
            f"已关闭的 {len(closed)} 单中赢单 {len(won)} 单",
            icon=":material/handshake:",
            **kpi,
        )
        st.metric(
            "平均销售周期",
            f"{cycle:.0f} 天" if pd.notna(cycle) else "–",
            "从创建到赢单",
            icon=":material/schedule:",
            **kpi,
        )

bookings_slot.echarts_chart(
    charts.bookings(
        data.bookings_by_month(deals, filters.months), data.milestones(filters)
    ),
    height=CHART_HEIGHT,
    alt="月度赢单金额及本月预测",
)

quarter_start = pd.Timestamp(date.today()).to_period("Q").start_time.date()
quarter_end = pd.Timestamp(date.today()).to_period("Q").end_time.date()
quarter_bookings = won.loc[won["close_date"] >= quarter_start, "amount"].sum()
quarterly_quota = max(won["amount"].sum() / max(filters.months / 3, 1) * 1.15, 1)
days_elapsed = (date.today() - quarter_start).days + 1
quarter_days = (quarter_end - quarter_start).days + 1
quota_slot.echarts_chart(
    charts.quota_gauge(
        quarter_bookings, quarterly_quota, pace=days_elapsed / quarter_days * 100
    ),
    height=CHART_HEIGHT,
    alt="本季度签单额占季度目标的比例",
)

flow_slot.echarts_chart(
    charts.pipeline_flow(deals),
    height=CHART_HEIGHT,
    alt="按线索来源、套餐及结果统计的销售机会金额",
)
funnel_slot.echarts_chart(
    charts.stage_funnel(deals),
    height=CHART_HEIGHT,
    alt="显示各销售阶段机会数量的漏斗图",
)

owner_totals = (open_deals.groupby("owner")["amount"].sum() / 1_000).sort_values()
owner_event = owner_slot.echarts_chart(
    charts.pipeline_by_owner(owner_totals),
    on_select="rerun",
    height=DEALS_HEIGHT,
    alt="按负责人统计的进行中机会金额",
)
selected_owners = [
    owner_totals.index[index]
    for group in owner_event.selection.selected
    for index in group["data_indices"]
]
if selected_owners:
    owner_badge.badge(selected_owners[0], icon=":material/person:", color="primary")

table = deals if show_closed else open_deals
if selected_owners:
    table = table[table["owner"].isin(selected_owners)]
if open_pivot:
    explore_deals(table)
table = table.assign(
    is_open=table["stage"].isin(data.OPEN_STAGES),
).sort_values(["is_open", "close_date"], ascending=[False, True])
table = table.assign(
    actions=pd.Series(
        [[WON_ACTION, LOST_ACTION] if is_open else [] for is_open in table["is_open"]],
        index=table.index,
        dtype=object,
    ),
    stage=table["stage"].map(lambda stage: [display_label(stage)]),
    source=table["source"].map(display_label),
    plan=table["plan"].map(display_label),
    region=table["region"].map(display_label),
)[
    [
        "actions",
        "account",
        "stage",
        "amount",
        "probability",
        "weighted",
        "close_date",
        "owner",
        "source",
        "plan",
        "region",
    ]
]
deals_slot.dataframe(
    table,
    column_config={
        "actions": st.column_config.ButtonColumn(
            "",
            type="tertiary",
            pinned=True,
            key="deal_click",
            on_click=handle_deal_action,
            args=(table,),
        ),
        "account": st.column_config.TextColumn("客户", pinned=True),
        "stage": st.column_config.MultiselectColumn(
            "销售阶段",
            options=list(map(display_label, data.STAGES)),
            color=[STAGE_COLORS[stage] for stage in data.STAGES],
        ),
        "amount": st.column_config.NumberColumn("金额", format="$%,d"),
        "probability": st.column_config.ProgressColumn(
            "赢单概率", min_value=0, max_value=1, format="percent"
        ),
        "weighted": st.column_config.NumberColumn("加权金额", format="$%,d"),
        "close_date": st.column_config.DateColumn(
            "预计结单日期", format="YYYY-MM-DD"
        ),
        "owner": st.column_config.TextColumn("负责人"),
        "source": st.column_config.TextColumn("线索来源"),
        "plan": st.column_config.TextColumn("套餐"),
        "region": st.column_config.TextColumn("地区"),
    },
    hide_index=True,
    height=DEALS_HEIGHT,
    alt="各销售机会的阶段、金额和预计结单日期",
)
