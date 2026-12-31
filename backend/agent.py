"""
The LangGraph agent.

A LangGraph agent is a flowchart. Each NODE is a plain function that receives the state (a
dictionary) and returns the keys it wants to change. EDGES decide which node runs next.

    START -> classify --question--> resolve_entities -> generate_cypher -> run_cypher -> answer -> END
                |                         |                   ^                |
                |                         |                   +---- error -----+
                |                         +-- unclear name --> END
                |
                +------new_info----> extract_facts -> END
"""

import json
import os
import re
import string
from typing import Literal, TypedDict

from langchain.chat_models import init_chat_model
from langgraph.graph import END, START, StateGraph
from pydantic import BaseModel

from backend import prompts
from backend.db import get_schema_text, run_read
from backend.entities import describe_node, find_entities, find_mention
from backend.privacy import hide_mobile_numbers
from backend.facts import (
    ExtractedFacts,
    Label,
    ProposedFact,
    check_fact,
    describe,
    fact_exists,
    find_missing,
    get_entities,
)

llm = init_chat_model(os.environ["LLM_MODEL"])

MAX_ATTEMPTS = 2  # how many times the LLM may try to write a working query

# A name that matches several of these needs a question: two users called Priya Sharma
# are two different people. For other labels, several matches are all used.
ASK_WHICH_ONE = {"User", "City"}


class State(TypedDict):
    message: str  # what the person typed
    mentions: list[dict]  # nodes picked with "@" in the chat: exact, already found in the graph
    history: str  # the last few messages, as text
    intent: str  # "question" or "new_info"
    entities: list[dict]  # names in the message and how to find them in the graph
    cypher: str  # the generated query
    rows: list[dict]  # what the query returned (mobile numbers hidden)
    error: str  # why the query failed, or ""
    attempts: int  # how many queries were generated so far
    proposed_facts: list[dict]  # facts waiting to be confirmed
    answer: str  # the reply shown to the person


# --- What the LLM must return (structured output) ------------------------------------


class Intent(BaseModel):
    intent: Literal["question", "new_info"]


class Name(BaseModel):
    name: str
    label: Label


class Names(BaseModel):
    names: list[Name]


class CypherQuery(BaseModel):
    plan: str  # comes first, so the LLM thinks about the path before it writes the query
    cypher: str


def ask_llm(output_model, prompt):
    """Ask the LLM, and get the reply as a filled-in Pydantic model instead of text."""
    return llm.with_structured_output(output_model).invoke(prompt)


# --- Nodes ---------------------------------------------------------------------------


def classify(state: State):
    """Is the person asking something, or telling us something new?"""
    prompt = prompts.CLASSIFY.format(history=state["history"], message=state["message"])
    return {"intent": ask_llm(Intent, prompt).intent}


def resolve_entities(state: State):
    """Translate the names that were typed into node patterns that match the graph."""
    prompt = prompts.EXTRACT_NAMES.format(
        schema=get_schema_text(), history=state["history"], message=state["message"]
    )

    # Names picked with "@" are exact: they go in as they are.
    entities = [
        {"typed": node["name"], "label": node["label"], "graph_names": [describe_node(node)], "patterns": [pattern(node)]}
        for node in state["mentions"]
    ]  # fmt: skip
    picked = {node["name"].lower() for node in state["mentions"]}

    # The LLM finds the other names, which are looked up with the fuzzy search.
    for typed in ask_llm(Names, prompt).names:
        if typed.name.lower() in picked or typed.name.split(" (")[0].lower() in picked:
            continue  # already picked with "@"
        found = find_entities(typed.name, typed.label)
        if typed.label in ASK_WHICH_ONE and len(found) > 1:
            return {"answer": which_one(typed.name, found)}
        entities.append({
            "typed": typed.name,
            "label": typed.label,
            "graph_names": [describe_node(n) for n in found],  # shown on the page
            "patterns": [pattern(n) for n in found],  # given to the LLM
        })  # fmt: skip

    return {"entities": entities}


def generate_cypher(state: State):
    """Let the LLM write a query. On a retry it also sees what went wrong."""
    previous_error = ""
    if state["error"]:
        previous_error = prompts.PREVIOUS_ERROR.format(cypher=state["cypher"], error=state["error"])

    prompt = prompts.GENERATE_CYPHER.format(
        schema=get_schema_text(),
        entities=format_entities(state["entities"]),
        examples=prompts.CYPHER_EXAMPLES,
        history=state["history"],
        previous_error=previous_error,
        message=state["message"],
    )
    return {"cypher": ask_llm(CypherQuery, prompt).cypher.strip(), "attempts": state["attempts"] + 1}


def run_cypher(state: State):
    """Run the query, after checking that it only reads."""
    cypher = state["cypher"]
    if not cypher:  # the LLM decided that no query can help
        return {"rows": [], "error": ""}

    forbidden = find_forbidden_keyword(cypher)
    if forbidden:
        return {"rows": [], "error": f"Only reading is allowed, but the query contains {forbidden}."}

    try:
        rows = run_read(cypher)
    except Exception as error:  # e.g. a syntax error: the LLM gets another try
        return {"rows": [], "error": str(error)}

    # Turn special Neo4j values, such as dates, into plain text. Then hide mobile numbers,
    # before the rows reach the LLM provider or the browser.
    return {"rows": hide_mobile_numbers(json.loads(json.dumps(rows, default=str))), "error": ""}


def answer(state: State):
    """Write the reply, using only the rows that came back."""
    prompt = prompts.ANSWER.format(
        history=state["history"],
        message=state["message"],
        cypher=state["cypher"] or "(none)",
        rows=json.dumps(state["rows"], ensure_ascii=False),
        error=state["error"] or "(none)",
    )
    return {"answer": llm.invoke(prompt).text}


def extract_facts(state: State):
    """Turn new information into proposed facts. Nothing is written here."""
    prompt = prompts.EXTRACT_FACTS.format(
        schema=get_schema_text(), history=state["history"], message=state["message"]
    )
    extracted = ask_llm(ExtractedFacts, prompt)

    proposed, problems = [], []
    for fact in extracted.aliases + extracted.relations:
        problem = check_fact(fact) or use_graph_names(fact) or report_missing(fact)
        if problem:
            problems.append(f"Sorry, I can't add this: {describe(fact)}. The reason: {problem}.")
            continue
        status = "already_exists" if fact_exists(fact) else "new"
        proposed.append(
            ProposedFact(
                fact=fact, text=describe(fact), status=status, original_text=state["message"]
            ).model_dump()
        )

    return {"proposed_facts": proposed, "answer": facts_reply(proposed, problems, extracted.contains_question)}


# --- Helpers used by the nodes ---------------------------------------------------------

# CALL followed by a name runs a procedure (apoc, dbms, ...). CALL { ... } is a harmless subquery.
FORBIDDEN = r"\b(CREATE|MERGE|DELETE|DETACH|SET|REMOVE|DROP|FOREACH|LOAD\s+CSV|CALL\s+\w+)"


def find_forbidden_keyword(cypher):
    match = re.search(FORBIDDEN + r"\b", cypher, re.IGNORECASE)
    return match.group(1) if match else None


def pattern(node):
    """The Cypher pattern for a found node. Example: (:User {user_id: "U00042"})"""
    if node["label"] == "User":
        return f'(:User {{user_id: "{node["user_id"]}"}})  // {node["name"]}, {node["city"]}'
    if node["label"] == "City":
        return f'(:City {{name: "{node["name"]}", state: "{node["state"]}"}})'
    return f'(:{node["label"]} {{name: "{node["name"]}"}})'


def which_one(typed, found):
    options = "\n".join(describe_node(node) for node in found[:8])
    more = f"\n... and {len(found) - 8} more" if len(found) > 8 else ""
    tip = " The user id is enough." if found[0]["label"] == "User" else ""
    return f'More than one match for "{typed}":\n{options}{more}\nWhich one do you mean?{tip}'


def format_entities(entities):
    """One line per name, for the generate_cypher prompt."""
    lines = []
    for e in entities:
        found = " or ".join(e["patterns"]) or "not in the graph"
        lines.append(f'- {e["label"]} "{e["typed"]}": {found}')
    return "\n".join(lines) or "(none)"


def use_graph_names(fact):
    """Replace the typed names with graph names. Returns the problem if a name is unclear."""
    for entity in get_entities(fact):
        found = find_entities(entity.name, entity.label)
        if len(found) > 1:
            options = ", ".join(describe_node(node) for node in found[:5])
            return f'"{entity.name}" could be {options}. Please say it again with the user id or exact name'
        if len(found) == 1:
            entity.name, entity.user_id = found[0]["name"], found[0]["user_id"]
        else:
            entity.name = string.capwords(entity.name)  # a new health issue or goal: "Vertigo"
    return None


def report_missing(fact):
    missing = find_missing(fact)
    return f'there is no {missing.label} called "{missing.name}" in the graph' if missing else None


def facts_reply(proposed, problems, contains_question):
    parts = list(problems)
    has_new = any(p["status"] == "new" for p in proposed)
    if has_new:
        parts.append("Here is what I understood. Shall I add it to the graph?")
    elif proposed:
        parts.append("The graph already has this.")
    elif not problems:
        parts.append(
            "I couldn't find a fact that I can add. The chat can add a user's health issues, "
            "goals, profession and referrals. Profile details such as name, mobile number, "
            "date of birth, city and language can only be changed by the user in their profile."
        )
    if contains_question:
        parts.append("You can ask your question again after confirming." if has_new else "You can ask your question now.")
    return " ".join(parts)


# --- Edges -----------------------------------------------------------------------------


def after_classify(state: State):
    return "resolve_entities" if state["intent"] == "question" else "extract_facts"


def after_resolve(state: State):
    return END if state["answer"] else "generate_cypher"  # an answer here means "which one?"


def after_run(state: State):
    return "generate_cypher" if state["error"] and state["attempts"] < MAX_ATTEMPTS else "answer"


builder = StateGraph(State)
builder.add_node("classify", classify)
builder.add_node("resolve_entities", resolve_entities)
builder.add_node("generate_cypher", generate_cypher)
builder.add_node("run_cypher", run_cypher)
builder.add_node("answer", answer)
builder.add_node("extract_facts", extract_facts)

builder.add_edge(START, "classify")
builder.add_conditional_edges("classify", after_classify, ["resolve_entities", "extract_facts"])
builder.add_conditional_edges("resolve_entities", after_resolve, ["generate_cypher", END])
builder.add_edge("generate_cypher", "run_cypher")
builder.add_conditional_edges("run_cypher", after_run, ["generate_cypher", "answer"])
builder.add_edge("answer", END)
builder.add_edge("extract_facts", END)

graph = builder.compile()


def initial_state(message, history, mentions=()):
    """mentions: the names picked with "@", as [{"label", "name", "user_id"}]."""
    found = [find_mention(m["label"], m["name"], m.get("user_id")) for m in mentions]
    return {
        # The "@" only marks a picked name; the LLM reads the message without it.
        "message": message.replace("@", "") if mentions else message,
        "mentions": [node for node in found if node],  # a pick that is not in the graph is left out
        "history": "\n".join(f"{m['role']}: {m['content']}" for m in history) or "(none)",
        "intent": "",
        "entities": [],
        "cypher": "",
        "rows": [],
        "error": "",
        "attempts": 0,
        "proposed_facts": [],
        "answer": "",
    }


RESULT_KEYS = ["answer", "intent", "cypher", "rows", "proposed_facts"]


def run_agent(message, history=(), mentions=()):
    """Run the agent on one message. history is a list of {"role", "content"}."""
    return graph.invoke(initial_state(message, history, mentions))


def stream_agent(message, history=(), mentions=()):
    """Run the agent like run_agent, but yield an event each time a node starts or finishes.

    The browser uses these events to show progress ("Writing a Cypher query...") while it waits.
    stream_mode "tasks" reports nodes starting and finishing; "values" gives the whole state after
    every step, and the last one is the final result.

    Events:  {"event": "start", "node": "generate_cypher"}
             {"event": "done", "node": "generate_cypher", "cypher": "...", ...what the node changed}
             {"event": "result", "answer": "...", "intent": ..., "cypher": ..., "rows": [...], ...}
    """
    state = {}
    for mode, chunk in graph.stream(initial_state(message, history, mentions), stream_mode=["tasks", "values"]):
        if mode == "values":
            state = chunk
        elif "result" in chunk:  # a node finished
            changes = dict(chunk["result"] or {})
            if "rows" in changes:  # the rows come once, in the result; here only their number
                changes["row_count"] = len(changes.pop("rows"))
            yield {"event": "done", "node": chunk["name"], **changes}
        else:  # a node started
            yield {"event": "start", "node": chunk["name"]}

    yield {"event": "result", **{key: state[key] for key in RESULT_KEYS}}
