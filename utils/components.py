"""Shared UI pieces for the Nimbus BI demo: headers, card menus, and drawers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Any, Literal, TypeAlias

import streamlit as st
from utils import assistant, charts, data
from utils.definitions import DEFINITIONS
from utils.localization import display_label
from utils.formatting import change, money, signed_pct

if TYPE_CHECKING:
    import pandas as pd

    from streamlit.delta_generator import DeltaGenerator

BadgeColor: TypeAlias = Literal[
    "red", "orange", "yellow", "blue", "green", "violet", "gray", "primary"
]

STATUS_COLORS: dict[str, BadgeColor] = {
    "Healthy": "green",
    "Needs attention": "yellow",
    "At risk": "red",
    "Churned": "gray",
}
STATUS_ICONS = {
    "Healthy": ":material/check_circle:",
    "Needs attention": ":material/error:",
    "At risk": ":material/warning:",
    "Churned": ":material/do_not_disturb_on:",
}
PLAN_COLORS: dict[str, BadgeColor] = {
    "Starter": "gray",
    "Pro": "blue",
    "Enterprise": "violet",
}
STAGE_COLORS: dict[str, BadgeColor] = {
    "Prospecting": "gray",
    "Discovery": "blue",
    "Proposal": "violet",
    "Negotiation": "orange",
    "Closed won": "green",
    "Closed lost": "red",
}

VIEW_ACTION = ":material/side_navigation: 查看"
# Marks a certified metric, like a verified badge in a BI tool.
VERIFIED = ":green-badge[:material/verified:]"
_CARD_ACTIONS = {
    "ask": ":material/auto_awesome: 问 AI",
    "measured": ":material/menu_book: 指标口径",
    "sql": ":material/data_object: SQL 查询",
    "feedback": ":material/rate_review: 反馈",
}


def section_header(
    title: str, *, help: str | None = None, sql: str | None = None
) -> DeltaGenerator:
    """Render a section title and return a right-aligned container for actions.

    With ``sql``, the section's query from ``DEFINITIONS`` opens from a popover.
    """
    with st.container(horizontal=True, vertical_alignment="center"):
        st.subheader(title, help=help, anchor=False)
        actions = st.container(
            horizontal=True,
            horizontal_alignment="right",
            vertical_alignment="center",
            width="content",
        )
    if sql:
        with actions.popover("SQL", icon=":material/data_object:", type="tertiary"):
            st.caption(f"**{DEFINITIONS[sql].title}** 使用的查询")
            st.code(DEFINITIONS[sql].sql, language="sql", width=560)
    return actions


def card_header(
    title: str,
    caption: str | None = None,
    *,
    certified: bool = False,
    help: str | None = None,
) -> DeltaGenerator:
    """Render a card title row and return a right-aligned container for controls."""
    with st.container(horizontal=True, vertical_alignment="center", gap="small"):
        with st.container(gap=None):
            st.markdown(
                f"**{title}** {VERIFIED}" if certified else f"**{title}**", help=help
            )
            if caption:
                st.caption(caption)
        controls = st.container(
            horizontal=True,
            horizontal_alignment="right",
            vertical_alignment="center",
            width="content",
        )
    return controls


def card_menu(
    controls: DeltaGenerator, card: str, toggles: dict[str, str] | None = None
) -> None:
    """Add a ⋮ menu with Ask AI, the card's definition, SQL query, and a feedback form.

    ``toggles`` maps Session State keys to option labels such as ``"forecast"``.
    Picking one flips its flag in the menu's callback, so the card already reads
    the new value when it redraws, and the option shows "Show" or "Hide".
    """
    toggles = toggles or {}
    key = f"{card}_menu"

    def label(option: str) -> str:
        if option in toggles:
            if st.session_state.get(option, False):
                return f":material/visibility_off: 隐藏{toggles[option]}"
            return f":material/add_chart: 显示{toggles[option]}"
        return _CARD_ACTIONS[option]

    def flip_toggle() -> None:
        if st.session_state[key] in toggles:
            flag = st.session_state[key]
            st.session_state[flag] = not st.session_state.get(flag, False)

    # A label that is only a menu icon (with no ``icon``) hides the chevron.
    choice = controls.menu_button(
        ":material/more_vert:",
        ["ask", *toggles, *(a for a in _CARD_ACTIONS if a != "ask")],
        format_func=label,
        type="tertiary",
        key=key,
        help="更多选项",
        on_click=flip_toggle,
    )
    if choice == "ask":
        assistant.ask_ai_drawer(card)
    elif choice == "measured":
        definition_drawer(card)
    elif choice == "sql":
        sql_dialog(card)
    elif choice == "feedback":
        feedback_dialog(card)


@st.dialog("指标口径", position="right", width=520, icon=":material/menu_book:")
def definition_drawer(card: str) -> None:
    definition = DEFINITIONS[card]
    st.subheader(definition.title, anchor=False)
    with st.container(horizontal=True, gap="small"):
        st.badge("已认证", icon=":material/verified:", color="green")
        st.badge(definition.owner, icon=":material/groups:", color="gray")
        st.badge(definition.refresh, icon=":material/update:", color="gray")
    st.markdown(definition.measures)
    st.markdown("**查询**")
    st.code(definition.sql, language="sql")


@st.dialog("SQL 查询", width="medium", icon=":material/data_object:")
def sql_dialog(card: str) -> None:
    definition = DEFINITIONS[card]
    st.caption(
        f"**{definition.title}** 使用的查询，{definition.refresh}更新"
    )
    st.code(definition.sql, language="sql")


@st.dialog("反馈", icon=":material/rate_review:")
def feedback_dialog(card: str) -> None:
    definition = DEFINITIONS[card]
    st.markdown(f"**{definition.title}** 准确且有用吗？")
    rating = st.feedback("thumbs", key=f"{card}_rating")
    st.text_area(
        "补充说明",
        placeholder="有哪些信息缺失或需要更正？",
        key=f"{card}_comment",
    )
    if st.button("提交", type="primary", disabled=rating is None, key=f"{card}_send"):
        st.toast(f"感谢反馈！{definition.owner}将查看你的意见。", icon=":material/check:")
        st.rerun()


def account_columns(*, compact: bool = False, key: str) -> dict[str, Any]:
    """Column configuration for account tables, with a drawer button column."""
    columns: dict[str, Any] = {
        "view": st.column_config.ButtonColumn(
            "",
            type="tertiary",
            pinned=True,
            key=key,
            help="打开客户详情",
        ),
        "name": st.column_config.TextColumn("客户", pinned=True),
        "plan": st.column_config.MultiselectColumn(
            "套餐",
            options=list(map(display_label, data.PLANS)),
            color=[PLAN_COLORS[p] for p in data.PLANS],
        ),
        "mrr": st.column_config.NumberColumn("MRR", format="$%,d"),
        "mrr_trend": st.column_config.AreaChartColumn(
            "趋势", color="auto", y_min=0, width="small"
        ),
        "health": st.column_config.ProgressColumn(
            "健康度",
            min_value=0,
            max_value=100,
            format="%d",
            color="auto",
            width="small",
        ),
        "status": st.column_config.MultiselectColumn(
            "状态",
            options=list(map(display_label, data.STATUSES)),
            color=[STATUS_COLORS[s] for s in data.STATUSES],
        ),
        "products": st.column_config.MultiselectColumn(
            "产品", options=list(map(display_label, data.PRODUCTS)), color="auto"
        ),
        "region": st.column_config.TextColumn("地区"),
        "industry": st.column_config.TextColumn("行业"),
        "seats": st.column_config.NumberColumn("席位数", format="localized"),
        "owner": st.column_config.TextColumn("负责人"),
        "renewal_date": st.column_config.DateColumn("续约日期", format="YYYY-MM-DD"),
    }
    if compact:
        for column in ("status", "region", "industry", "seats", "owner", "products"):
            columns[column] = None
    return columns


def account_table(accounts: pd.DataFrame) -> pd.DataFrame:
    """Shape accounts for display: list-valued badge columns and a view button."""
    table = accounts.copy()
    table["view"] = VIEW_ACTION
    table["plan"] = table["plan"].map(lambda value: [display_label(value)])
    table["status"] = table["status"].map(lambda value: [display_label(value)])
    table["products"] = table["products"].map(
        lambda values: list(map(display_label, values))
    )
    table["region"] = table["region"].map(display_label)
    table["industry"] = table["industry"].map(display_label)
    order = ["view", "name", "plan", "mrr", "mrr_trend", "health", "status", "products"]
    rest = ["region", "industry", "seats", "owner", "renewal_date"]
    return table[order + rest]


def open_clicked_account(table: pd.DataFrame, key: str) -> None:
    """Open the account drawer when a view button in ``table`` was clicked."""
    click = st.session_state.get(key)
    if click is not None:
        account_drawer(table.index[click.row])


@st.dialog("客户详情", position="right", width=560, icon=":material/domain:")
def account_drawer(account_id: str) -> None:
    accounts, history = data.load_book()
    account = accounts.loc[account_id].to_dict()

    st.subheader(account["name"], anchor=False)
    with st.container(horizontal=True, gap="small"):
        st.badge(
            display_label(account["plan"]),
            icon=":material/workspace_premium:",
            color=PLAN_COLORS[account["plan"]],
        )
        st.badge(display_label(account["region"]), icon=":material/public:", color="gray")
        st.badge(
            display_label(account["status"]),
            icon=STATUS_ICONS[account["status"]],
            color=STATUS_COLORS[account["status"]],
        )

    mrr_history = history.loc[[account_id]].iloc[0]
    three_months_ago = float(mrr_history.iloc[-4])
    mrr_col, seats_col, health_col = st.columns(3)
    mrr_col.metric(
        "MRR",
        money(account["mrr"]),
        signed_pct(change(account["mrr"], three_months_ago)),
        delta_description="较 3 个月前",
        border=True,
        height="stretch",
    )
    seats_col.metric("席位数", f"{account['seats']:,}", border=True, height="stretch")
    health_col.metric(
        "健康度", f"{account['health']}/100", border=True, height="stretch"
    )

    with st.container(border=True):
        st.markdown("**MRR 历史趋势**")
        st.echarts_chart(
            charts.account_mrr(mrr_history),
            height=200,
            alt=f"{account['name']} 的月度经常性收入历史",
        )

    with st.container(border=True):
        st.markdown("**产品使用情况**")
        peers = accounts[accounts["plan"] == account["plan"]]
        plan_average = [
            sum(values) / len(peers) for values in zip(*peers["adoption"], strict=True)
        ]
        st.echarts_chart(
            charts.product_adoption(account["adoption"], plan_average),
            height=280,
            alt=f"{account['name']} 的产品使用情况与同套餐平均值对比",
        )

    products = " ".join(f":violet-badge[{display_label(product)}]" for product in account["products"])
    st.table(
        {
            ":material/person: 客户成功负责人": account["owner"],
            ":material/factory: 行业": display_label(account["industry"]),
            ":material/calendar_month: 开始合作日期": account[
                "customer_since"
            ].strftime("%Y-%m-%d"),
            ":material/event_repeat: 续约日期": account["renewal_date"].strftime(
                "%Y-%m-%d"
            ),
            ":material/sentiment_satisfied: NPS": str(account["nps"]),
            ":material/widgets: 产品": products,
        },
        border="horizontal",
        alt=f"{account['name']} 的基本信息",
    )

    with st.container(horizontal=True, horizontal_alignment="right"):
        action = st.menu_button(
            "操作",
            [
                ":material/event: 安排季度业务回顾",
                ":material/mail: 联系客户联系人",
                ":material/flag: 标记待审核",
            ],
            icon=":material/bolt:",
            key="drawer_actions",
        )
        if st.button("完成", type="primary", key="drawer_done"):
            st.rerun()
    if action:
        st.toast(
            f"{action.split(': ', 1)[1]} · {account['name']}", icon=":material/check:"
        )
