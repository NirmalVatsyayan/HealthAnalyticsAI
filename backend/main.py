"""
The web API (FastAPI). It also serves the frontend: four pages, one per part of the app.

    uvicorn backend.main:app --reload

Then open http://localhost:8000. Interactive API docs: http://localhost:8000/docs

    Chat            index.html           /chat, /chat/stream, /graph, /facts/confirm
    Analytics       analytics.html       /analytics/chart, /dashboards
    Notifications   notifications.html   /notifications/preview, /notifications/generate, /campaigns
    Graph explorer  explore.html         /explore
    All three filter pages               /options, /users/count
"""

import json
import logging
from typing import Literal

from fastapi import FastAPI, HTTPException
from fastapi.responses import PlainTextResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from backend import analytics, dashboards, explore, notifications
from backend.agent import run_agent, stream_agent
from backend.db import PROJECT_FOLDER, driver, get_schema_text, refresh_schema_text
from backend.facts import Label, ProposedFact, check_fact, describe, find_missing, write_fact
from backend.filters import Filters, count_users, get_options, search_users
from backend.graph_view import build_graph_view

app = FastAPI(title="HealthAnalyticsAI")


@app.middleware("http")
async def always_check_for_newer_files(request, call_next):
    """Without this, a browser may keep using an old copy of a page or script for a while after
    it changed. "no-cache" makes it ask every time whether its copy is still current. If it is,
    the answer is a short "304 Not Modified", so this costs almost nothing."""
    response = await call_next(request)
    response.headers.setdefault("Cache-Control", "no-cache")
    return response


def ndjson(events, what):
    """Send events one line of JSON at a time (NDJSON), as they happen, so the page can show progress.
    The status code is sent before the first event, so an error must be sent as an event too."""

    def lines():
        try:
            for event in events:
                yield json.dumps(event, ensure_ascii=False, default=str) + "\n"
        except Exception as error:
            logging.exception("%s failed", what)
            yield json.dumps({"event": "error", "detail": f"{what} failed: {error}"}) + "\n"

    return StreamingResponse(lines(), media_type="application/x-ndjson")


# --- Chat ---------------------------------------------------------------------------


class Message(BaseModel):
    role: Literal["user", "assistant"]
    content: str


class Mention(BaseModel):
    """A name picked with "@" in the chat box, e.g. {"label": "HealthIssue", "name": "Diabetes"}."""

    label: Label
    name: str  # a city as "Pune, Maharashtra"
    user_id: str | None = None  # for a user


class ChatRequest(BaseModel):
    message: str
    history: list[Message] = []
    mentions: list[Mention] = []


class ConfirmRequest(BaseModel):
    facts: list[ProposedFact]


class GraphRequest(BaseModel):
    message: str
    cypher: str
    rows: list[dict] = []


@app.post("/chat")
def chat(request: ChatRequest):
    """Run the agent on one message."""
    history = [message.model_dump() for message in request.history[-6:]]
    try:
        state = run_agent(request.message, history, [m.model_dump() for m in request.mentions])
    except Exception as error:  # e.g. a wrong API key, or Neo4j is not running
        logging.exception("The agent failed")
        raise HTTPException(status_code=500, detail=f"The agent failed: {error}")

    keys = ["answer", "intent", "cypher", "rows", "proposed_facts"]
    return {key: state[key] for key in keys}


@app.post("/chat/stream")
def chat_stream(request: ChatRequest):
    """Like /chat, but reports progress. The reply is one line of JSON per event (NDJSON):
    a "start" and a "done" event for every step of the agent, then one "result" event,
    which holds the same fields as the reply of /chat. The page shows each step as it happens."""
    history = [message.model_dump() for message in request.history[-6:]]
    mentions = [m.model_dump() for m in request.mentions]
    return ndjson(stream_agent(request.message, history, mentions), "The agent")


@app.post("/graph")
def graph_view(request: GraphRequest):
    """The nodes and relationships behind an answer, for drawing. See backend/graph_view.py."""
    try:
        return build_graph_view(request.message, request.cypher, request.rows)
    except Exception as error:
        logging.exception("Drawing the graph failed")
        raise HTTPException(status_code=500, detail=f"Drawing the graph failed: {error}")


@app.post("/facts/confirm")
def confirm_facts(request: ConfirmRequest):
    """Write confirmed facts. They come from the browser, so they are checked again."""
    written, rejected = [], []
    for proposed in request.facts:
        fact = proposed.fact
        problem = check_fact(fact)
        if not problem and find_missing(fact):
            problem = f"there is no {find_missing(fact).label} called {find_missing(fact).name}"
        if problem:
            rejected.append({"fact": describe(fact), "reason": problem})
        else:
            write_fact(fact, proposed.original_text)
            written.append(describe(fact))

    if written:
        refresh_schema_text()  # so a new health issue or goal shows up straight away
    return {"written": written, "rejected": rejected}


# --- Filters (analytics, notifications, graph explorer) --------------------------------


@app.get("/options")
def options():
    """Everything the filter form can offer: cities, professions, health issues, ...
    and the dimensions a chart can count by."""
    return {**get_options(), "dimensions": analytics.list_dimensions()}


@app.post("/users/count")
def users_count(filters: Filters):
    """How many users match the filters."""
    return count_users(filters)


@app.get("/users/search")
def users_search(q: str = ""):
    """Users whose name contains q, whose user id starts with q, or whose mobile number is q."""
    return search_users(q)


# --- Analytics ------------------------------------------------------------------------


@app.post("/analytics/chart")
def chart(request: analytics.ChartRequest):
    """The numbers for one chart."""
    if request.x not in analytics.DIMENSIONS or (request.split and request.split not in analytics.DIMENSIONS):
        raise HTTPException(status_code=400, detail="Unknown dimension")
    return analytics.chart_data(request)


@app.get("/dashboards")
def list_dashboards():
    return dashboards.list_dashboards()


@app.post("/dashboards")
def save_dashboard(dashboard: dashboards.Dashboard):
    """Create a dashboard (without an id) or replace a saved one (with its id)."""
    return dashboards.save_dashboard(dashboard)


@app.delete("/dashboards/{dashboard_id}")
def delete_dashboard(dashboard_id: str):
    dashboards.delete_dashboard(dashboard_id)
    return {"deleted": dashboard_id}


# --- Notifications ----------------------------------------------------------------------


@app.post("/notifications/preview")
def preview_notifications(request: notifications.NotificationRequest):
    """Messages for the first few matching users, to check the instruction. Nothing is saved."""
    try:
        *_, result = notifications.generate(request, notifications.PREVIEW_USERS)
    except Exception as error:  # e.g. a wrong API key
        logging.exception("The preview failed")
        raise HTTPException(status_code=500, detail=f"The preview failed: {error}")
    return result


@app.post("/notifications/generate")
def generate_notifications(request: notifications.NotificationRequest):
    """Messages for every matching user (up to 500), with progress events. Saved as a campaign."""
    return ndjson(notifications.generate_campaign(request), "Writing the messages")


@app.get("/campaigns")
def list_campaigns():
    return notifications.list_campaigns()


@app.get("/campaigns/{campaign_id}")
def get_campaign(campaign_id: str):
    campaign = notifications.get_campaign(campaign_id)
    if not campaign:
        raise HTTPException(status_code=404, detail="No such campaign")
    return campaign


@app.delete("/campaigns/{campaign_id}")
def delete_campaign(campaign_id: str):
    notifications.delete_campaign(campaign_id)
    return {"deleted": campaign_id}


# --- Graph explorer -------------------------------------------------------------------


@app.post("/explore")
def explore_graph(request: explore.ExploreRequest):
    """The matching users and what they are connected to, for drawing."""
    return explore.explore(request)


# --- Other ----------------------------------------------------------------------------


@app.get("/schema", response_class=PlainTextResponse)
def schema():
    """The description of the graph that the LLM sees."""
    return get_schema_text()


@app.get("/health")
def health():
    """Can we reach Neo4j?"""
    try:
        driver.verify_connectivity()
    except Exception as error:
        raise HTTPException(status_code=503, detail=f"Neo4j is not reachable: {error}")
    return {"status": "ok"}


# Must come last: "/" matches every path that no route above has claimed.
app.mount("/", StaticFiles(directory=PROJECT_FOLDER / "frontend", html=True))
