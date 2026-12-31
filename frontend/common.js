// Small helpers that every page uses.
//
// Text is always inserted with textContent, never innerHTML. That way text from users or
// from the LLM can never run as code in the page.

// --- Talking to the API ------------------------------------------------------------

// Some replies come as one line of JSON per event, sent while the server works (for example
// /chat/stream: one event when each step of the agent starts and finishes). This reads the
// reply piece by piece and hands out each event as soon as its line is complete, instead of
// waiting for the whole reply.
async function* streamJson(url, data) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  });
  if (!response.ok) throw new Error("Something went wrong.");

  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let unfinished = ""; // the start of a line whose end has not arrived yet
  while (true) {
    const { value, done } = await reader.read();
    if (done) break;
    const lines = (unfinished + value).split("\n");
    unfinished = lines.pop();
    for (const line of lines) if (line.trim()) yield JSON.parse(line);
  }
}

// Send a request and return the JSON reply. A failed request throws the server's explanation.
async function requestJson(method, url, data) {
  const response = await fetch(url, {
    method,
    headers: { "Content-Type": "application/json" },
    body: data === undefined ? undefined : JSON.stringify(data),
  });
  if (!response.ok) {
    const problem = await response.json().catch(() => ({}));
    throw new Error(typeof problem.detail === "string" ? problem.detail : "Something went wrong.");
  }
  return response.json();
}

const getJson = (url) => requestJson("GET", url);
const postJson = (url, data) => requestJson("POST", url, data);
const deleteJson = (url) => requestJson("DELETE", url);

// --- Building parts of the page ---------------------------------------------------------

// Create an element, e.g. element("p", "Hello", "intro")
function element(tag, text = "", className = "") {
  const node = document.createElement(tag);
  node.textContent = text;
  node.className = className;
  return node;
}

// A table with one column per key of the rows, e.g. rowsTable([{ city: "Pune", users: 386 }])
function rowsTable(rows) {
  const columns = Object.keys(rows[0]);
  const table = element("table");

  const header = table.createTHead().insertRow();
  for (const column of columns) header.append(element("th", column));

  const body = table.createTBody();
  for (const row of rows) {
    const line = body.insertRow();
    for (const column of columns) {
      const value = row[column];
      line.insertCell().textContent = typeof value === "object" ? JSON.stringify(value) : value;
    }
  }

  const scrollBox = element("div", "", "table-box");
  scrollBox.append(table);
  return scrollBox;
}

function seconds(milliseconds) {
  return `${(milliseconds / 1000).toFixed(1)} s`;
}

function shorten(text, length) {
  return text.length > length ? text.slice(0, length - 1) + "…" : text;
}

// A section that opens with a click, holding a query: "How this was counted", "The query", ...
function querySection(title, cypher, parameters = {}) {
  const details = element("details");
  details.append(element("summary", title), element("pre", cypher));
  if (Object.keys(parameters).length > 0) {
    details.append(element("p", "With these values for the $parameters:"), element("pre", JSON.stringify(parameters, null, 2)));
  }
  return details;
}

// A numbered step of a page: a card with "(1) Who gets the message" at the top.
// head is the top line (more can be added on its right), body is where the step's content goes.
function stepCard(number, title) {
  const card = element("section", "", "step-card");
  const head = element("div", "", "step-head");
  head.append(element("span", String(number), "step-number"), element("h3", title));
  const body = element("div", "", "step-body");
  card.append(head, body);
  return { card, head, body };
}

// Ask the browser to save text as a file, e.g. a CSV of messages.
function download(filename, text, type = "text/csv") {
  const link = element("a");
  link.href = URL.createObjectURL(new Blob([text], { type }));
  link.download = filename;
  link.click();
  URL.revokeObjectURL(link.href);
}

// Mark the current mode in the bar at the top.
for (const link of document.querySelectorAll(".modes a")) {
  const page = location.pathname.split("/").pop() || "index.html";
  if (link.getAttribute("href") === page) link.setAttribute("aria-current", "page");
}
