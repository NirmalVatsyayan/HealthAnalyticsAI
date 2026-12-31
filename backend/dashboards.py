"""
Dashboards: named collections of charts, shown as the tabs of the analytics page
("Overview", "Users", ...). There can be any number of them.

A chart stores only its settings (what to count, how to draw it, which filters), never the
numbers. The numbers are counted again every time the dashboard opens, so they are always up
to date. Saved in data/dashboards.json (see storage.py).
"""

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel

from backend import storage
from backend.filters import Filters

ChartType = Literal["bar", "stacked", "grouped", "line", "pie", "heatmap", "number", "table"]


class Chart(BaseModel):
    id: str = ""
    title: str
    chart_type: ChartType = "bar"
    x: str = "age_group"  # a key of analytics.DIMENSIONS
    split: str | None = None
    filters: Filters = Filters()
    top: int | None = None  # keep only the biggest groups
    percent: bool = False  # show each bar as 100%, split into shares
    width: Literal["half", "full"] | None = None  # half: 1 of the 2 columns; None: chosen by chart type


class Dashboard(BaseModel):
    id: str = ""
    name: str
    charts: list[Chart] = []
    updated_at: str = ""


def list_dashboards():
    dashboards = storage.load("dashboards")
    if not dashboards:  # the first time: start with an example
        dashboards = [save_dashboard(example_dashboard())]
    return dashboards


def get_dashboard(dashboard_id):
    return next((d for d in storage.load("dashboards") if d["id"] == dashboard_id), None)


def save_dashboard(dashboard):
    """Create the dashboard (if it has no id yet) or replace the saved one. Returns it as saved."""
    dashboard.id = dashboard.id or storage.new_id()
    for chart in dashboard.charts:
        chart.id = chart.id or storage.new_id()
    dashboard.updated_at = datetime.now(timezone.utc).isoformat(timespec="seconds")

    # A saved dashboard keeps its place (the order of the tabs). A new one goes at the end.
    saved = dashboard.model_dump(mode="json")
    dashboards = storage.load("dashboards")
    ids = [d["id"] for d in dashboards]
    if dashboard.id in ids:
        dashboards[ids.index(dashboard.id)] = saved
    else:
        dashboards.append(saved)
    storage.save("dashboards", dashboards)
    return saved


def delete_dashboard(dashboard_id):
    storage.save("dashboards", [d for d in storage.load("dashboards") if d["id"] != dashboard_id])


def example_dashboard():
    return Dashboard(
        name="Overview",
        charts=[
            Chart(title="Users", chart_type="number"),
            Chart(title="Women aged 18 to 45 with PCOD/PCOS", chart_type="number",
                  filters=Filters(genders=["female"], age_min=18, age_max=45, health_issues=["PCOD/PCOS"])),
            Chart(title="Age vs health issues", chart_type="heatmap", x="age_group", split="health_issue"),
            Chart(title="Health issue groups by profession", chart_type="stacked", x="profession",
                  split="health_group", percent=True),
            Chart(title="Users per state (top 10)", chart_type="bar", x="state", top=10),
            Chart(title="Goals of women and men", chart_type="grouped", x="goal", split="gender",
                  filters=Filters(genders=["female", "male"])),
            Chart(title="New users per month", chart_type="line", x="joined_month"),
            Chart(title="Preferred languages", chart_type="pie", x="language"),
        ],
    )  # fmt: skip
