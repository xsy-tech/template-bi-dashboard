"""Accounts: a searchable customer book with a brushable scatter plot.

The cards cross-filter (brushing the scatter plot filters the table), so they
share one load instead of running as independent fragments. The page still
paints its layout first: it draws every card's frame, header, and skeleton,
then loads the book once and fills each card. On reruns, such as typing in the
search box, each skeleton keeps the previous table mounted until its new
content arrives, so the tables update in place.
"""

from datetime import date, timedelta

import pandas as pd
from streamlit_pivot import st_pivot_table
from utils import charts, data
from utils.localization import display_label
from utils.components import (
    STATUS_ICONS,
    account_columns,
    account_table,
    card_header,
    card_menu,
    open_clicked_account,
    section_header,
)

import streamlit as st

CARD_HEIGHT = 340
TABLE_HEIGHT = 460

# The pivot only handles scalar columns, so list-valued fields such as
# products and the MRR trend are left out.
PIVOT_FIELDS = {
    "name": "客户",
    "region": "地区",
    "industry": "行业",
    "plan": "套餐",
    "status": "状态",
    "owner": "负责人",
    "customer_since": "开始合作日期",
    "renewal_date": "续约日期",
    "mrr": "MRR",
    "seats": "席位数",
    "health": "健康度",
    "nps": "NPS",
}


@st.dialog("客户数据透视", width="large", icon=":material/pivot_table_chart:")
def explore_accounts(accounts: pd.DataFrame) -> None:
    st.caption(
        f"当前筛选条件下有 {len(accounts)} 个客户。可拖动字段调整行、列和值，"
        "或点击单元格查看对应的客户。"
    )
    # A named index would show up as an extra pivot field, so drop it.
    source = accounts[list(PIVOT_FIELDS)].copy()
    for column in ("region", "industry", "plan", "status"):
        source[column] = source[column].map(display_label)
    source = source.rename(columns=PIVOT_FIELDS)
    st_pivot_table(
        source.reset_index(drop=True),
        key="accounts_pivot",
        rows=["地区", "行业"],
        columns=["套餐"],
        values=["MRR", "健康度"],
        aggregation={"MRR": "sum", "健康度": "avg"},
        number_format={
            "MRR": "$,.0f",
            "健康度": ",.0f",
            "席位数": ",.0f",
            "NPS": ",.0f",
        },
        show_subtotals=True,
        row_sort={"by": "value", "direction": "desc", "value_field": "MRR"},
        sorters={
            "套餐": list(map(display_label, data.PLANS)),
            "状态": list(map(display_label, data.STATUSES)),
        },
        filter_fields=["状态", "负责人"],
        conditional_formatting=[
            {"type": "data_bars", "apply_to": ["MRR"], "fill": "gradient"}
        ],
        export_filename="nimbus_accounts",
        max_height=520,
    )


filters = data.current_filters()

actions = section_header(
    "客户档案",
    help="查看各客户的套餐、收入、健康度和续约日期。",
    sql="accounts",
)

with st.container(horizontal=True, vertical_alignment="center"):
    query = st.text_input(
        "搜索客户",
        type="search",
        placeholder="按客户名称、负责人或行业搜索",
        live=True,
        label_visibility="collapsed",
        key="account_search",
    )
    statuses = st.pills(
        "状态",
        data.STATUSES,
        selection_mode="multi",
        default=data.STATUSES[:3],
        format_func=lambda status: f"{STATUS_ICONS[status]} {display_label(status)}",
        key="account_status",
        label_visibility="collapsed",
        width="content",
    )


def matching_accounts(accounts: pd.DataFrame) -> pd.DataFrame:
    """Apply the global filters, the status pills, and the search box."""
    accounts = data.filter_accounts(accounts, filters)
    accounts = accounts[accounts["status"].isin(statuses or data.STATUSES)]
    if query:
        haystack = (
            accounts["name"]
            + " "
            + accounts["owner"]
            + " "
            + accounts["industry"]
            + " "
            + accounts["industry"].map(display_label)
        )
        accounts = accounts[haystack.str.contains(query, case=False, regex=False)]
    return accounts


def export_csv() -> bytes:
    # Called only when the button is clicked, so the button renders before the
    # data has loaded.
    accounts, _ = data.load_book()
    return data.accounts_csv(matching_accounts(accounts))


actions.download_button(
    "导出",
    export_csv,
    file_name="nimbus_accounts.csv",
    mime="text/csv",
    icon=":material/download:",
    on_click="ignore",
)

# Layout first: draw every card's frame, header, and skeleton before loading.
scatter_col, renewals_col = st.columns([3, 2])
scatter_card = scatter_col.container(border=True, height="stretch")
with scatter_card:
    controls = card_header(
        "健康度与收入",
        "气泡大小表示席位数。使用图表的选区工具筛选客户。",
        certified=True,
    )
    card_menu(controls, "health_scatter")

with renewals_col.container(border=True, height="stretch"):
    renewals_controls = card_header("即将续约", "未来 90 天内，按续约日期升序排列")
    renewals_slot = st.skeleton(height=CARD_HEIGHT)

with st.container(border=True):
    table_controls = card_header("全部客户", "按 MRR 从高到低排列")
    table_badge = table_controls.empty()
    open_pivot = table_controls.button(
        "数据透视",
        icon=":material/pivot_table_chart:",
        help="在数据透视表中分析这些客户",
    )
    table_slot = st.skeleton(height=TABLE_HEIGHT)

# The scatter plot loads the book inside its own skeleton, so the loader's
# spinner text labels it. The other skeletons fill once that load finishes.
with scatter_card, st.skeleton(height=CARD_HEIGHT):
    book, _ = data.load_book()
    accounts = matching_accounts(book)
    event = st.echarts_chart(
        charts.health_scatter(accounts),
        on_select="rerun",
        # No key: a keyed chart would keep its brush indices when the search
        # changes the data, so they would point at different accounts.
        height=CARD_HEIGHT,
        alt="按套餐区分客户的健康度与 MRR",
    )

# Brush selections come back as indices into each plan's series.
brushed: list[str] = []
for group in event.selection.selected:
    plan_ids = accounts.index[accounts["plan"] == data.PLANS[group["series_index"]]]
    brushed += [plan_ids[index] for index in group["data_indices"]]

horizon = date.today() + timedelta(days=90)
renewals = accounts[(accounts["renewal_date"] <= horizon) & (accounts["mrr"] > 0)]
renewals_controls.badge(f"{len(renewals)} 个客户", color="gray")
renewal_table = account_table(renewals.sort_values("renewal_date"))[
    ["view", "name", "renewal_date", "mrr"]
]
renewals_slot.dataframe(
    renewal_table,
    column_config=account_columns(key="renewal_click"),
    hide_index=True,
    height=CARD_HEIGHT,
    alt="未来 90 天内续约的客户",
)
open_clicked_account(renewal_table, "renewal_click")

table_accounts = accounts.loc[brushed] if brushed else accounts
if brushed:
    table_badge.badge(
        f"图表选区 · {len(table_accounts)} / {len(accounts)} 个客户",
        icon=":material/select_all:",
        color="primary",
    )
else:
    table_badge.badge(f"{len(accounts)} 个客户", color="gray")
if open_pivot:
    explore_accounts(table_accounts)
table = account_table(table_accounts.sort_values("mrr", ascending=False))
table_slot.dataframe(
    table,
    column_config=account_columns(key="account_click"),
    hide_index=True,
    height=TABLE_HEIGHT,
    alt="全部客户",
)
open_clicked_account(table, "account_click")
