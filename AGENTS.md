# Repository Guidelines

## Project Structure

Nimbus BI is a Streamlit revenue dashboard for a fictional SaaS company. `streamlit_app.py` registers the three pages and renders the shared toolbar with URL-bound filters. `app_pages/` contains the Overview, Accounts, and Pipeline views.

- `utils/data.py` generates synthetic datasets and applies shared filters. `utils/definitions.py` holds metric definitions and their reference SQL.
- `utils/charts.py`, `utils/components.py`, and `utils/formatting.py` provide shared chart, UI, and formatting helpers. `utils/assistant.py` implements the simulated Ask AI drawer using the same filtered data.
- `.streamlit/config.toml` defines the light and dark themes. `static/` holds the SVG logos and icon, and `preview.png` shows the dashboard.

## Local Development

Run these commands from the repository root with a Python virtual environment active.

- `python -m pip install -r requirements.txt` installs the dependencies, including the pinned Streamlit preview wheel used by the layout-first loading code.
- `python -m streamlit run streamlit_app.py` launches the dashboard locally. Open the URL printed in the terminal.
- `python -m compileall -q streamlit_app.py app_pages utils` checks Python syntax without starting Streamlit.

When the project requires a database, connect to an externally provisioned instance using the connection settings supplied for the environment. Do not install or start a database locally, including in a local container.

## Coding Style

Use four-space indentation, `snake_case` for modules and functions, and `UPPER_SNAKE_CASE` for constants. Follow nearby type annotations. Keep page-specific layout in `app_pages/` and reuse shared helpers for filters, metrics, and formatting. The repository has no configured formatter or linter.

## Testing

The repository has no automated suite or coverage threshold. Smoke-test the affected pages with synthetic data. For filter changes, reload a filtered URL and check that Reset restores the defaults. For chart or metric changes, verify affected selections, drill-downs, and Ask AI answers against the same filtered view.

## Commits and Pull Requests

Git history starts with `init version` and establishes no commit format. Use a short, descriptive subject such as `Fix pipeline totals after filtering`. In pull requests, summarize the affected pages, record verification steps, link the issue when available, and include screenshots for visual changes.

## Code Discovery

Index the repository with codebase-memory-mcp when needed. Prefer `search_graph`, `trace_path`, and `get_code_snippet` for source navigation.
