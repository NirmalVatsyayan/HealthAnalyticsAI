"""
Turns an answer into a picture of the graph, as in the Neo4j browser.

The query that answered the question usually returns numbers and names ("V Kohli", 973), which
cannot be drawn. So the LLM writes a second query that returns the PATHS behind the answer:
the nodes (circles) and relationships (arrows) that the answer was counted from. The browser
draws them with the vis-network library.

The same safety rules as for answering apply: a check for words that change data, and a read
transaction in which Neo4j itself refuses to change data.
"""

import json

from pydantic import BaseModel

from backend import prompts
from backend.agent import MAX_ATTEMPTS, ask_llm, find_forbidden_keyword
from backend.db import get_schema_text, run_read_graph


class GraphQuery(BaseModel):
    cypher: str


def build_graph_view(message, cypher, rows):
    """Returns {"cypher", "nodes", "relationships", "highlight", "cut_off"}. nodes is empty if nothing could be drawn."""
    previous_error = ""
    graph = {"nodes": [], "relationships": [], "highlight": [], "cut_off": False}
    graph_cypher = ""

    for _ in range(MAX_ATTEMPTS):
        prompt = prompts.GRAPH_VIEW.format(
            schema=get_schema_text(),
            message=message,
            cypher=cypher,
            rows=json.dumps(rows[:20], ensure_ascii=False),
            previous_error=previous_error,
        )
        graph_cypher = ask_llm(GraphQuery, prompt).cypher.strip()

        forbidden = find_forbidden_keyword(graph_cypher)
        if forbidden:
            error = f"Only reading is allowed, but the query contains {forbidden}."
        else:
            try:
                graph = run_read_graph(graph_cypher)
                if graph["nodes"]:
                    break
                error = "The query returned no nodes or paths. Return paths, such as RETURN p."
            except Exception as exception:  # e.g. a syntax error: the LLM gets another try
                error = str(exception)

        previous_error = prompts.PREVIOUS_ERROR.format(cypher=graph_cypher, error=error)

    return {"cypher": graph_cypher, **graph}
