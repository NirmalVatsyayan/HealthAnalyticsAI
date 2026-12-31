"""
Personalised notifications: one instruction, a separate message for every user.

1. Filters pick the users (see filters.py).
2. You write one instruction in English, for example "Invite them to tomorrow's 7 am yoga
   session for back pain. Mention their goal."
3. The LLM writes a message for each user, using a few facts about them, in their preferred
   language. It writes 10 messages per request, and 4 requests run at the same time.

Only what a message needs is sent to the LLM provider: user id, first name, age, gender, city,
language, profession, current health issues and goals. Never the surname, mobile number or
date of birth.

Messages are only written here, not sent: the users are fake, and no SMS or WhatsApp service
is connected. Each run is saved as a "campaign" in data/campaigns.json.
"""

import json
import os
from concurrent.futures import ThreadPoolExecutor
from datetime import date, datetime, timezone
from functools import cache
from typing import Literal

from langchain.chat_models import init_chat_model
from pydantic import BaseModel

from backend import prompts, storage
from backend.db import run_read
from backend.filters import Filters, count_users, where_clause

BATCH_SIZE = 10  # users per LLM request
PARALLEL_REQUESTS = 4
MAX_USERS = 500  # per run, to keep the cost under control
PREVIEW_USERS = 5

CHANNELS = {
    "whatsapp": "a WhatsApp message: at most 400 characters, friendly, one or two emojis are fine",
    "sms": "an SMS: at most 160 characters, no emojis",
    "push": "a push notification on the phone: at most 120 characters",
}


class NotificationRequest(BaseModel):
    filters: Filters = Filters()
    instruction: str
    channel: Literal["whatsapp", "sms", "push"] = "whatsapp"
    language: Literal["preferred", "english"] = "preferred"
    name: str = ""  # the campaign's name


class UserMessage(BaseModel):
    user_id: str
    message: str


class Messages(BaseModel):
    messages: list[UserMessage]


@cache
def get_llm():
    # A small, cheap model is enough for short messages. Change it with NOTIFICATION_MODEL in .env.
    return init_chat_model(os.environ.get("NOTIFICATION_MODEL", "openai:gpt-5.4-mini"))


PROFILES_QUERY = """
MATCH (u:User)
{where}
WITH u ORDER BY u.user_id LIMIT $limit
MATCH (u)-[:LIVES_IN]->(c:City)
MATCH (u)-[:PREFERS_LANGUAGE]->(l:Language)
RETURN u.user_id AS user_id,
       split(u.name, ' ')[0] AS first_name,
       duration.between(u.dob, date()).years AS age,
       u.gender AS gender,
       c.name AS city,
       l.name AS language,
       COLLECT { MATCH (u)-[:WORKS_AS]->(p:Profession) RETURN p.name }[0] AS profession,
       COLLECT { MATCH (u)-[r:HAS_HEALTH_ISSUE {status: 'active'}]->(h:HealthIssue)
                 RETURN h.name + ' (' + r.severity + ')' } AS health_issues,
       COLLECT { MATCH (u)-[:HAS_GOAL]->(g:Goal) RETURN g.name } AS goals
"""


def get_profiles(filters, limit):
    """The facts about each user that a message may use. The first users by user id."""
    where, params = where_clause(filters)
    # replace(), not format(): the query's own { } would confuse format()
    return run_read(PROFILES_QUERY.replace("{where}", where), max_rows=limit, limit=limit, **params)


def write_messages(request, profiles):
    """Ask the LLM for the messages of up to BATCH_SIZE users. Returns {user_id: message}."""
    language_rule = (
        "Write each message in the user's preferred language, in the script usually used for it "
        "(for example Hindi and Marathi in Devanagari, Tamil in Tamil script)."
        if request.language == "preferred"
        else "Write every message in English."
    )
    prompt = prompts.NOTIFICATION.format(
        instruction=request.instruction,
        channel=CHANNELS[request.channel],
        today=date.today().strftime("%A, %d %B %Y"),  # the LLM does not know today's date by itself
        language_rule=language_rule,
        users=json.dumps(profiles, ensure_ascii=False),
    )
    reply = get_llm().with_structured_output(Messages).invoke(prompt)
    wanted = {p["user_id"] for p in profiles}
    return {m.user_id: m.message for m in reply.messages if m.user_id in wanted}


def generate(request, limit):
    """Write messages for the first `limit` matching users. Yields progress, then the result.

    Events: {"event": "progress", "done": 20, "total": 120}
            {"event": "result", "messages": [...], "matching_users": 386, "missing": 0}
    """
    profiles = get_profiles(request.filters, limit)
    batches = [profiles[i : i + BATCH_SIZE] for i in range(0, len(profiles), BATCH_SIZE)]
    written = {}

    yield {"event": "progress", "done": 0, "total": len(profiles)}
    with ThreadPoolExecutor(PARALLEL_REQUESTS) as pool:
        for messages in pool.map(lambda batch: write_messages(request, batch), batches):
            written.update(messages)
            yield {"event": "progress", "done": len(written), "total": len(profiles)}

    rows = [
        {
            "user_id": p["user_id"],
            "first_name": p["first_name"],
            "language": p["language"] if request.language == "preferred" else "English",
            "message": written.get(p["user_id"], ""),
        }
        for p in profiles
    ]
    yield {
        "event": "result",
        "messages": rows,
        "profiles": profiles,  # what the LLM was told about each user
        "matching_users": count_users(request.filters)["users"],
        "missing": sum(1 for row in rows if not row["message"]),
    }


def generate_campaign(request):
    """Write messages for every matching user (up to MAX_USERS) and save them as a campaign."""
    result = None
    for event in generate(request, MAX_USERS):
        if event["event"] == "result":
            result = event
        else:
            yield event

    campaign = {
        "id": storage.new_id(),
        "name": request.name or request.instruction[:60],
        "created_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        **request.model_dump(mode="json", exclude={"name"}),
        "matching_users": result["matching_users"],
        "messages": result["messages"],
    }
    storage.save("campaigns", storage.load("campaigns") + [campaign])
    yield {"event": "result", **result, "campaign": campaign}


def list_campaigns():
    """Newest first, without the messages (they are loaded when a campaign is opened)."""
    campaigns = sorted(storage.load("campaigns"), key=lambda c: c["created_at"], reverse=True)
    return [{**{k: v for k, v in c.items() if k != "messages"}, "message_count": len(c["messages"])} for c in campaigns]


def get_campaign(campaign_id):
    return next((c for c in storage.load("campaigns") if c["id"] == campaign_id), None)


def delete_campaign(campaign_id):
    storage.save("campaigns", [c for c in storage.load("campaigns") if c["id"] != campaign_id])
