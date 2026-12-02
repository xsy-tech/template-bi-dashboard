"""Nimbus BI: a revenue intelligence dashboard for a fictional B2B SaaS company.

Demonstrates:
- Layout-first loading: every page paints its frames, titles, and controls
  first, and ``st.skeleton`` holds each slow card at its final size. Cached
  reruns update cards in place, and slow loads show their spinner text on the
  skeleton. The overview loads its cards concurrently in
  ``@st.fragment(parallel=True)`` fragments; the accounts and pipeline pages
  cross-filter between cards, so they draw every skeleton first and fill
  them once the shared data has loaded.
- A toolbar of global filters bound to the URL with ``bind="query-params"``
  (period, regions and plans in a popover, and chart annotations)
- Certified-metric badges, section SQL popovers, and ``st.menu_button`` card
  menus with definition drawers, SQL, feedback, and chart toggles
- ``st.echarts_chart`` for stacked areas with a forecast and a year-earlier
  comparison, milestone annotations, hatched projections, waterfalls, donuts,
  heatmaps, funnels, sankeys, gauges, and brushable scatter plots, including
  selection-driven cross-filtering
- ``st.dataframe`` with ``ButtonColumn`` row actions, ``MultiselectColumn``
  colored badges, and sparkline / progress columns
- ``@st.dialog(position="right")`` side drawers for account and metric details
- An Ask AI drawer, from the header or any card's ⋮ menu: a simulated
  assistant with ``st.chat_message``, ``st.chat_input``, a compact
  ``st.status`` over a step timeline, ``st.write_stream``, and ``st.feedback``.
  It answers from the same data and filters as the cards, without a model.
- ``streamlit-pivot`` (a Components v2 package) in a large ``@st.dialog``
  for drag-and-drop pivoting and cell drill-down of the accounts and deals
  tables
- Dual light/dark custom theme (``.streamlit/config.toml``) with validated
  chart palettes, Geist fonts, and compact dashboard padding

The layout-first loading needs a Streamlit build with the ``st.skeleton``
changes from streamlit/streamlit#17920 and #17924 (see ``requirements.txt``).

All data is synthetic. Replace the generators in ``utils/data.py`` with your
own queries.
"""

from pathlib import Path

from utils import assistant, data
from utils.localization import PAGE_TITLES, display_label, localize_controls

import streamlit as st

st.set_page_config(
    page_title="Nimbus BI",
    page_icon=":material/insights:",
    layout="wide",
)

STATIC = Path(__file__).parent / "static"
logo_variant = "dark" if st.context.theme.type == "dark" else "light"
st.logo(
    STATIC / f"logo-{logo_variant}.svg", icon_image=STATIC / "icon.svg", size="large"
)

page = st.navigation(
    [
        st.Page(
            "app_pages/overview.py",
            title=PAGE_TITLES["overview"],
            icon=":material/insights:",
            default=True,
        ),
        st.Page(
            "app_pages/accounts.py",
            title=PAGE_TITLES["accounts"],
            icon=":material/groups:",
            url_path="accounts",
        ),
        st.Page(
            "app_pages/pipeline.py",
            title=PAGE_TITLES["pipeline"],
            icon=":material/filter_alt:",
            url_path="pipeline",
        ),
    ],
    position="top",
)

localize_controls()


def reset_filters() -> None:
    # Bound widgets are reset by assigning their keys in a callback.
    st.session_state.period = data.DEFAULT_PERIOD
    st.session_state.regions = []
    st.session_state.plans = []
    st.session_state.annotations = False


period_labels = {period: f"{months} 个月" for period, months in data.PERIODS.items()}
# Streamlit initializes bound widgets from the URL at the start of each run.
# Upgrade older links to the current option labels before rendering widgets.
upgraded_link = False
for filter_key, labels in {
    "period": period_labels,
    "regions": {region: display_label(region) for region in data.REGIONS},
    "plans": {plan: display_label(plan) for plan in data.PLANS},
}.items():
    values = st.query_params.get_all(filter_key)
    localized = [labels.get(value, value) for value in values]
    if localized != values:
        st.query_params[filter_key] = localized
        upgraded_link = True
if upgraded_link:
    st.rerun()


# The entrypoint draws the page title and the global filters, so every page
# shares them. The filter summary is filled in once the widgets have run.
with st.container(horizontal=True, vertical_alignment="center"):
    with st.container(gap=None):
        st.title(page.title, icon=page.icon, anchor=False)
        summary = st.empty()
    st.button(
        "重置",
        icon=":material/restart_alt:",
        type="tertiary",
        on_click=reset_filters,
        help="重置时间范围、筛选条件和图表事件标注",
    )
    if st.button(
        "问 AI",
        icon=":material/auto_awesome:",
        help="根据当前筛选条件询问本页数据",
    ):
        assistant.ask_ai_drawer(page.url_path or "overview")

with st.container(horizontal=True, vertical_alignment="center", gap="medium"):
    st.segmented_control(
        "时间范围",
        list(data.PERIODS),
        format_func=period_labels.__getitem__,
        default=data.DEFAULT_PERIOD,
        required=True,
        key="period",
        bind="query-params",
        label_visibility="collapsed",
    )
    with st.popover("筛选", icon=":material/tune:"):
        st.pills(
            "地区",
            data.REGIONS,
            selection_mode="multi",
            format_func=display_label,
            key="regions",
            help="留空时包含所有地区。",
            bind="query-params",
        )
        st.pills(
            "套餐",
            data.PLANS,
            selection_mode="multi",
            format_func=display_label,
            key="plans",
            help="留空时包含所有套餐。",
            bind="query-params",
        )
        st.caption("筛选条件随网址保存，可分享当前视图。")
    st.toggle(
        "事件标注",
        value=False,
        key="annotations",
        bind="query-params",
        help="在时间序列图表中标记产品和定价事件。",
    )

summary.caption(data.current_filters().describe())

page.run()
