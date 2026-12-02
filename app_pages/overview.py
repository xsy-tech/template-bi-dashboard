"""Overview: revenue KPIs and charts that load concurrently, layout first.

The main script paints the page layout right away: section headers, card
frames and titles, and an ``st.skeleton`` sized like each card's content. It
calls each card's ``@st.fragment(parallel=True)`` inside its skeleton, so the
fragments load concurrently and each one's first element replaces its
skeleton. Cached reruns update the cards in place without a skeleton.

A card with its own controls (MRR by plan) must draw them inside its fragment,
so that using them reruns only that card. It draws its frame, header, and
skeleton itself.
"""

from utils import charts, data
from utils.components import (
    account_columns,
    account_table,
    card_header,
    card_menu,
    open_clicked_account,
    section_header,
)
from utils.definitions import DEFINITIONS
from utils.localization import display_label
from utils.formatting import change, money, signed_pct, signed_pts

import streamlit as st

# Each skeleton has the height of the content that replaces it, so nothing
# moves when the data arrives.
KPI_HEIGHT = 186
CHART_HEIGHT = 320
USAGE_HEIGHT = 260
DRILLDOWN_HEIGHT = 444  # The industry and top-accounts cards
KPIS = {
    "arr": ("年度经常性收入", ":material/payments:", "area"),
    "net_new_mrr": ("净新增 MRR", ":material/trending_up:", "bar"),
    "nrr": ("净收入留存率", ":material/autorenew:", "line"),
    "gross_churn": ("月度总流失率", ":material/trending_down:", "bar"),
}

filters = data.current_filters()


def export_csv() -> bytes:
    # Called only when the button is clicked, so the button renders before the
    # data has loaded.
    accounts, _ = data.load_book()
    return data.accounts_csv(data.filter_accounts(accounts, filters))


@st.fragment(parallel=True)
def kpi_card(kpi: str, filters: data.Filters) -> None:
    """One certified KPI. The page calls it inside its ``st.skeleton``."""
    accounts, history = data.load_book()
    ids = data.filter_accounts(accounts, filters).index
    series = data.monthly_kpis(history, ids, filters.months)[kpi]
    first, last = series.iloc[0], series.iloc[-1]
    window = f"较 {filters.months} 个月前"
    if kpi == "arr":
        value, delta, description = money(last), signed_pct(change(last, first)), window
    elif kpi == "net_new_mrr":
        average = series.iloc[1:-1].mean()
        value, delta = money(last), signed_pct(change(last, average))
        description = "较期间平均值"
    elif kpi == "nrr":
        value, delta, description = f"{last:.1f}%", signed_pts(last - first), window
    else:
        value = f"{last:.1f}%"
        delta = signed_pts(last - series.iloc[1:].mean())
        description = "较期间平均值"
    label, icon, chart_type = KPIS[kpi]
    st.metric(
        f"{label} :green[:material/verified:]",
        value,
        delta,
        delta_color="inverse" if kpi == "gross_churn" else "normal",
        delta_description=description,
        chart_data=series.iloc[1:],
        chart_type=chart_type,
        icon=icon,
        border=True,
        help=DEFINITIONS[kpi].measures,
        height=KPI_HEIGHT,
    )


@st.fragment(parallel=True)
def mrr_growth_card(filters: data.Filters) -> None:
    """MRR by plan, with a $/% view and a menu with forecast and comparison."""
    with st.container(border=True, height="stretch"):
        controls = card_header(
            "各套餐的 MRR", "按套餐堆叠展示月度经常性收入", certified=True
        )
        view = controls.segmented_control(
            "显示方式",
            ["$", "%"],
            default="$",
            required=True,
            key="growth_view",
            label_visibility="collapsed",
            help="显示 MRR 金额或各套餐占比",
        )
        card_menu(
            controls,
            "mrr_by_plan",
            {"mrr_forecast": "预测", "mrr_compare": "上年同期"},
        )
        with st.skeleton(height=CHART_HEIGHT):
            accounts, history = data.load_book()
            region_accounts = accounts[accounts["region"].isin(filters.regions)]
            monthly = data.mrr_by_plan(history, region_accounts, filters.months)
            year_earlier = None
            if st.session_state.get("mrr_compare"):
                year_earlier = data.mrr_by_plan(
                    history, region_accounts, filters.months, years_back=1
                )
            st.echarts_chart(
                charts.mrr_growth(
                    monthly,
                    filters.plans,
                    share=view == "%",
                    forecast=data.mrr_forecast(monthly)
                    if st.session_state.get("mrr_forecast")
                    else None,
                    year_earlier=year_earlier,
                    milestones=data.milestones(filters),
                ),
                height=CHART_HEIGHT,
                alt="各套餐的月度经常性收入趋势",
            )


@st.fragment(parallel=True)
def mrr_bridge_chart(filters: data.Filters) -> None:
    accounts, history = data.load_book()
    ids = data.filter_accounts(accounts, filters).index
    movements = data.mrr_movements(history, ids, filters.months)
    st.echarts_chart(
        charts.mrr_bridge(movements),
        height=CHART_HEIGHT,
        alt=f"MRR 从 {money(movements['start'])} 变为 {money(movements['end'])}",
    )


@st.fragment(parallel=True)
def usage_chart(filters: data.Filters) -> None:
    matrix = data.usage_matrix(data.load_usage(), filters.regions)
    st.echarts_chart(
        charts.usage_heatmap(matrix),
        height=USAGE_HEIGHT,
        alt="按星期和 UTC 小时统计的产品会话量",
    )


@st.fragment
def industry_drilldown(filters: data.Filters) -> None:
    """Donut of MRR by industry that filters the top-accounts table on click.

    This is a regular (not parallel) fragment because a click in the table
    opens a dialog, and selecting a slice reruns only this section.
    """
    accounts, _ = data.load_book()
    accounts = data.filter_accounts(accounts, filters)
    active = accounts[accounts["mrr"] > 0]
    by_industry = (
        active.groupby("industry")["mrr"].sum().reindex(data.INDUSTRIES, fill_value=0)
    )

    mix_col, table_col = st.columns([2, 3])
    with mix_col.container(border=True, height="stretch"):
        controls = card_header(
            "各行业收入",
            "点击扇区筛选客户",
            certified=True,
        )
        card_menu(controls, "industry_mix")
        event = st.echarts_chart(
            charts.industry_mix(by_industry),
            on_select="rerun",
            height=CHART_HEIGHT + 40,
            alt="各行业 MRR 占比",
        )

    selected = [
        data.INDUSTRIES[index]
        for group in event.selection.selected
        for index in group["data_indices"]
    ]
    top = active[active["industry"].isin(selected)] if selected else active
    top = top.nlargest(10, "mrr")

    with table_col.container(border=True, height="stretch"):
        controls = card_header(
            "重要客户",
            f"{display_label(selected[0])}行业客户，按 MRR 排列"
            if selected
            else "按 MRR 从高到低排列",
        )
        if selected:
            controls.badge(
                display_label(selected[0]), icon=":material/filter_alt:", color="primary"
            )
        table = account_table(top)
        st.dataframe(
            table,
            column_config=account_columns(compact=True, key="top_accounts_click"),
            hide_index=True,
            height=CHART_HEIGHT + 40,
            alt="按月度经常性收入排列的重要客户",
        )
        open_clicked_account(table, "top_accounts_click")


actions = section_header(
    "收入",
    help="经认证的指标，由收入运营团队负责，每小时更新。",
    sql="revenue",
)
actions.badge("实时", icon=":material/radio_button_checked:", color="green")
actions.download_button(
    "导出",
    export_csv,
    file_name="nimbus_accounts.csv",
    mime="text/csv",
    icon=":material/download:",
    on_click="ignore",
)

# The main script draws every skeleton, so the page has its final layout from
# the first paint. Each KPI's metric replaces its skeleton when its data arrives.
with st.container(horizontal=True):
    for kpi in KPIS:
        with st.skeleton(height=KPI_HEIGHT):
            kpi_card(kpi, filters)

growth_col, bridge_col = st.columns([3, 2])
with growth_col:
    mrr_growth_card(filters)
with bridge_col.container(border=True, height="stretch"):
    controls = card_header(
        "MRR 变动",
        f"最近 {filters.months} 个月的 MRR 变动",
        certified=True,
    )
    card_menu(controls, "mrr_bridge")
    with st.skeleton(height=CHART_HEIGHT):
        mrr_bridge_chart(filters)

with st.container(border=True):
    controls = card_header(
        "Nimbus 使用时段",
        "按星期和 UTC 小时统计产品会话量，随地区筛选变化",
        certified=True,
    )
    card_menu(controls, "usage")
    with st.skeleton(height=USAGE_HEIGHT):
        usage_chart(filters)

# A regular fragment runs in the main script and blocks it while it loads, so
# it comes last, after every parallel fragment has started.
with st.skeleton(height=DRILLDOWN_HEIGHT):
    industry_drilldown(filters)
