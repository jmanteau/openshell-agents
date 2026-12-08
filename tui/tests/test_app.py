"""Headless smoke tests for the Textual app (no TTY required)."""

from openshell_agents_tui.app import AgentsApp
from textual.widgets import DataTable, RichLog, TabbedContent


async def test_app_boots_on_policy_tab():
    app = AgentsApp()
    async with app.run_test() as pilot:
        await pilot.pause()
        tabs = app.query_one(TabbedContent)
        assert tabs.active == "tab-policy"
        table = app.query_one("#policy-rules", DataTable)
        # Shipped policy.yaml has no active rules; the table shows a placeholder.
        assert table.row_count >= 1


async def test_switching_tabs_does_not_crash():
    app = AgentsApp()
    async with app.run_test() as pilot:
        for tab_id in (
            "tab-providers",
            "tab-image",
            "tab-sandbox",
            "tab-commands",
            "tab-policy",
        ):
            app.query_one(TabbedContent).active = tab_id
            await pilot.pause()
        log = app.query_one("#commands-log", RichLog)
        assert log is not None