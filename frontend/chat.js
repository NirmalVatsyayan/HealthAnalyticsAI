// The chat page: sends messages to the API and shows what comes back.
// Uses common.js (helpers) and graph.js (the graph picture).

const EXAMPLES = [
  "How many women aged 25 to 35 in Pune have PCOD?",
  "What are the top 5 health issues among IT professionals?",
  "Which two health issues do users most often have together?",
  "Which city has the most users with joint problems?",
  "How many users did U00041 bring in, directly or through the people they referred?",
  "Show the profile of U00042",
  "U00042 has knee pain",
];

const STORAGE_KEY = "healthanalyticsai-chat-conversations";

const messages = document.getElementById("messages");
const form = document.getElementById("form");
const input = document.getElementById("input");
const sendButton = document.getElementById("send");
const samples = document.getElementById("samples");
const samplesButton = document.getElementById("samples-button");
const newChatButton = document.getElementById("new-chat");
const conversationList = document.getElementById("conversations");

let busy = false; // true while waiting for a reply

// --- Conversations, saved in this browser ----------------------------------------------
//
// The server keeps no memory. Every conversation is saved in the browser's localStorage, so it
// is still there after a reload. Only this browser can see it. One conversation looks like:
//   { title, updated, messages: [{ role: "user", content }, { role: "assistant", content, cypher, rows, ... }] }

let conversations = loadConversations();
let current = null; // the open conversation, or null for a new chat without messages yet

function loadConversations() {
  try {
    return JSON.parse(localStorage.getItem(STORAGE_KEY)) ?? [];
  } catch {
    return [];
  }
}

function saveConversations() {
  try {
    localStorage.setItem(STORAGE_KEY, JSON.stringify(conversations));
  } catch {
    // Storage is full or turned off: the chat still works, it is just not saved.
  }
  renderConversationList();
}

function newChat() {
  current = null;
  messages.textContent = "";
  renderConversationList();
  input.focus();
}

function openConversation(conversation) {
  current = conversation;
  messages.textContent = "";
  for (const message of conversation.messages) {
    const bubble = addBubble(message.role, message.role === "user" ? message.content : "");
    if (message.role === "assistant") showReply(bubble, message);
  }
  renderConversationList();
}

function deleteConversation(conversation) {
  if (!confirm(`Delete the conversation "${conversation.title}"?`)) return;
  conversations = conversations.filter((c) => c !== conversation);
  saveConversations();
  if (conversation === current) newChat();
}

// The list in the sidebar, newest first. The open conversation is highlighted.
function renderConversationList() {
  conversationList.textContent = "";
  if (conversations.length === 0) {
    conversationList.append(element("p", "No conversations yet.", "empty"));
    return;
  }

  const newestFirst = [...conversations].sort((a, b) => b.updated - a.updated);
  for (const conversation of newestFirst) {
    const item = element("div", "", conversation === current ? "conversation current" : "conversation");
    const open = element("button", conversation.title, "open");
    const remove = element("button", "×", "delete");
    open.title = conversation.title; // the whole title, when it is too long to fit
    remove.title = "Delete";
    remove.setAttribute("aria-label", `Delete "${conversation.title}"`);
    open.disabled = remove.disabled = busy;
    open.onclick = () => openConversation(conversation);
    remove.onclick = () => deleteConversation(conversation);
    item.append(open, remove);
    conversationList.append(item);
  }
}

// What the server gets as "history": the last 6 messages of the open conversation.
function historyForServer() {
  if (!current) return [];
  return current.messages.slice(-6).map((message) => ({
    role: message.role,
    content: message.facts_outcome ? `${message.content}\n${message.facts_outcome}` : message.content,
  }));
}

// --- Sending ---------------------------------------------------------------------

async function sendMessage(text, mentions = []) {
  const history = historyForServer(); // taken before the new message is added
  if (!current) {
    current = { title: shorten(text, 40), updated: Date.now(), messages: [] };
    conversations.push(current);
  }
  const conversation = current;
  conversation.messages.push({ role: "user", content: text });
  conversation.updated = Date.now();
  saveConversations();

  addBubble("user", text);
  const bubble = addBubble("assistant", "");
  const progress = new Progress(bubble);
  setBusy(true);

  try {
    let reply = null;
    for await (const event of streamJson("chat/stream", { message: text, history, mentions })) {
      if (event.event === "start") progress.start(event.node);
      if (event.event === "done") progress.done(event);
      if (event.event === "error") throw new Error(event.detail);
      if (event.event === "result") reply = event;
    }
    progress.stop();

    // Everything needed to show this reply again later, when the conversation is reopened.
    const message = {
      role: "assistant",
      content: reply.answer,
      question: text,
      cypher: reply.cypher,
      rows: reply.rows,
      proposed_facts: reply.proposed_facts,
      steps: progress.steps,
      total: progress.total,
    };
    conversation.messages.push(message);
    conversation.updated = Date.now();
    saveConversations();
    showReply(bubble, message);
  } catch (error) {
    progress.stop();
    bubble.textContent = error.message;
    bubble.classList.add("error");
  }

  setBusy(false);
  bubble.scrollIntoView({ block: "nearest" });
}

// Fill an assistant bubble: the answer, then the sections and buttons under it.
function showReply(bubble, message) {
  bubble.textContent = message.content;
  if (message.steps?.length > 0) bubble.append(stepsSummary(message.steps, message.total));
  if (message.cypher) bubble.append(howIFoundThis(message.cypher, message.rows));
  if (message.cypher && message.rows.length > 0) {
    bubble.append(graphButton(message.question, message.cypher, message.rows));
  }
  if (message.proposed_facts?.length > 0) bubble.append(factsCard(message));
}

function setBusy(value) {
  busy = value;
  const buttons = document.querySelectorAll("#send, #samples-button, #samples button, #new-chat, #conversations button");
  for (const button of buttons) button.disabled = busy;
  if (busy) toggleSamples(false);
  else input.focus();
}

// --- Building parts of the page ----------------------------------------------------

function addBubble(role, text) {
  const bubble = element("div", text, `bubble ${role}`);
  messages.append(bubble);
  bubble.scrollIntoView({ block: "end" });
  return bubble;
}

// The collapsible section with the query and its result rows.
function howIFoundThis(cypher, rows) {
  const details = element("details");
  details.append(
    element("summary", "How I found this"),
    element("p", "1. Your question was translated into Cypher, the query language of Neo4j:"),
    element("pre", cypher),
    element("p", `2. The graph returned ${rows.length} ${rows.length === 1 ? "row" : "rows"}:`),
  );
  if (rows.length > 0) details.append(rowsTable(rows));
  details.append(element("p", "3. The answer above was written from these rows only."));
  return details;
}

// The card that asks the user to confirm new facts. What the user chose is saved in the
// message, so a reopened conversation shows the outcome instead of the buttons again.
function factsCard(message) {
  const facts = message.proposed_facts;
  const card = element("div", "", "card");
  for (const fact of facts) {
    const line = element("div", fact.text + " ", "fact");
    line.append(element("span", fact.status, `status ${fact.status}`));
    card.append(line);
  }

  const newFacts = facts.filter((fact) => fact.status === "new");
  if (newFacts.length === 0) return card; // nothing to confirm
  if (message.facts_outcome) {
    card.append(element("p", message.facts_outcome));
    return card;
  }

  const confirm = element("button", "Confirm");
  const discard = element("button", "Discard", "secondary");
  const buttons = element("div", "", "buttons");
  buttons.append(confirm, discard);
  card.append(buttons);

  const finish = (outcome) => {
    buttons.replaceWith(element("p", outcome));
    message.facts_outcome = outcome;
    saveConversations();
  };

  discard.onclick = () => finish("Discarded. Nothing was saved.");
  confirm.onclick = async () => {
    confirm.disabled = discard.disabled = true;
    try {
      const result = await postJson("facts/confirm", { facts: newFacts });
      const lines = result.written.map((text) => `Added: ${text}`);
      for (const item of result.rejected) lines.push(`Not added: ${item.fact} (${item.reason})`);
      finish(lines.join("\n"));
    } catch (error) {
      buttons.replaceWith(element("p", error.message, "error"));
    }
  };
  return card;
}

// --- Progress: what the agent is doing right now ------------------------------------

// What to show when a step (a node of the agent, see backend/agent.py) starts and finishes.
// "done" gets the event, which holds what the step changed, for example the query it wrote.
const STEPS = {
  classify: {
    start: "Reading your message",
    done: (e) => (e.intent === "question" ? "It is a question" : "It is new information"),
  },
  resolve_entities: {
    start: "Looking up the names in the graph",
    done: (e) => {
      if (e.answer) return "A name fits more than one user or city";
      if (!e.entities?.length) return "No names to look up";
      const found = e.entities.map((x) => `${x.typed} → ${x.graph_names.join(" / ") || "not in the graph"}`);
      return `Found ${found.join(", ")}`;
    },
  },
  generate_cypher: {
    start: (attempt) => (attempt > 1 ? "Fixing the Cypher query" : "Writing a Cypher query"),
    done: (e) => (e.cypher ? "Wrote a Cypher query" : "No query needed"),
  },
  run_cypher: {
    start: "Running the query on Neo4j",
    done: (e) => (e.error ? "Neo4j rejected the query" : `Neo4j returned ${e.row_count} ${e.row_count === 1 ? "row" : "rows"}`),
  },
  answer: { start: "Writing the answer", done: () => "Answer written" },
  extract_facts: { start: "Turning your message into facts", done: () => "Facts ready to check" },
  // Not a node of the agent: the "Show the graph" button (see graphButton below).
  graph: { start: "Writing a query for the picture and running it" },
};

// A list of steps inside a bubble. The running step has a spinner and a clock that counts up,
// so it is clear that the app is working and not stuck.
class Progress {
  constructor(bubble) {
    this.list = element("ol", "", "steps");
    bubble.append(this.list);
    this.started = Date.now();
    this.current = null; // the step that is running
    this.starts = {}; // how often each node has started; generate_cypher can run twice
    this.steps = []; // the finished steps, saved with the reply: [{ label, failed, time }]
    this.timer = setInterval(() => this.tick(), 100);
  }

  start(node) {
    this.starts[node] = (this.starts[node] || 0) + 1;
    const text = STEPS[node]?.start ?? node;
    const label = typeof text === "function" ? text(this.starts[node]) : text;

    const item = element("li", "", "running");
    item.append(element("span", "", "icon"), element("span", label + "…", "label"), element("span", "", "time"));
    this.list.append(item);
    this.current = { item, began: Date.now() };
    item.scrollIntoView({ block: "nearest" });
  }

  done(event) {
    if (!this.current) return;
    const { item, began } = this.current;
    const step = {
      label: STEPS[event.node]?.done(event) ?? event.node,
      failed: Boolean(event.error),
      time: Date.now() - began,
    };
    this.steps.push(step);
    item.className = step.failed ? "failed" : "finished";
    item.querySelector(".label").textContent = step.label;
    item.querySelector(".time").textContent = seconds(step.time);
    this.current = null;
  }

  tick() {
    if (this.current) this.current.item.querySelector(".time").textContent = seconds(Date.now() - this.current.began);
  }

  stop() {
    clearInterval(this.timer);
    this.total = Date.now() - this.started;
  }
}

// After the answer arrives, the steps move into a collapsed section under it.
function stepsSummary(steps, total) {
  const list = element("ol", "", "steps");
  for (const step of steps) {
    const item = element("li", "", step.failed ? "failed" : "finished");
    item.append(element("span", "", "icon"), element("span", step.label, "label"), element("span", seconds(step.time), "time"));
    list.append(item);
  }
  const details = element("details", "", "steps-summary");
  details.append(element("summary", `Steps (${seconds(total)})`), list);
  return details;
}

// --- The answer as a picture of the graph ---------------------------------------------

function graphButton(message, cypher, rows) {
  const box = element("div", "", "graph-area");
  const button = element("button", "Show the graph", "secondary small");
  box.append(button);

  button.onclick = async () => {
    // The same kind of progress line as for the answer: a spinner and a clock.
    const progress = new Progress(box);
    button.remove();
    progress.start("graph");

    try {
      const graph = await postJson("graph", { message, cypher, rows });
      progress.stop();
      progress.list.remove();
      if (graph.nodes.length === 0) {
        box.append(element("p", "There is nothing to draw for this answer.", "muted"));
        return;
      }
      box.closest(".bubble").classList.add("wide");
      // Large groups of users are drawn as a sample of 25 (see GRAPH_VIEW in backend/prompts.py).
      const users = graph.nodes.filter((node) => node.labels.includes("User")).length;
      box.append(graphPanel(graph, users >= 25 ? ["A sample of 25 users is drawn."] : []));
    } catch (error) {
      progress.stop();
      progress.list.remove();
      box.append(element("p", error.message, "error"));
    }
  };
  return box;
}

// --- Start -------------------------------------------------------------------------

form.onsubmit = (event) => {
  event.preventDefault(); // do not reload the page
  const text = input.value.trim();
  if (!text || sendButton.disabled) return;
  const picked = pickedNames(text);
  hideSuggestions();
  input.value = "";
  mentions = [];
  renderChips();
  sendMessage(text, picked);
};

// --- "@": pick exact names from the graph ----------------------------------------------
//
// Typing "@" opens a list of names from the graph: health issues, cities, users, ... Picking
// one puts "@Diabetes" in the message, and sends the exact node along with it, so the agent does
// not have to guess which "Diabetes" or which "Priya Sharma" is meant (see find_mention in
// backend/entities.py). Names typed without "@" are still looked up as before.

const suggestions = document.getElementById("suggestions");
const chips = document.getElementById("mention-chips");

// What can be picked: [key in /options, label in the graph, what the list calls it]
const PICKABLE = [
  ["health_issues", "HealthIssue", "Health issue"],
  ["health_groups", "HealthGroup", "Health issue group"],
  ["professions", "Profession", "Profession"],
  ["goals", "Goal", "Goal"],
  ["languages", "Language", "Language"],
  ["cities", "City", "City"],
  ["states", "State", "State"],
  ["countries", "Country", "Country"],
];

let mentions = []; // the picked names: { label, name, user_id, kind, text }, text as it is in the box
let choices = []; // what the open list shows
let active = 0; // the highlighted line of the list
let pickableNames = null; // loaded once, from /options

async function loadPickableNames() {
  if (!pickableNames) {
    const options = await getJson("options");
    pickableNames = PICKABLE.flatMap(([key, label, kind]) =>
      options[key].filter((name) => name !== "Not given").map((name) => ({ label, name, kind })),
    );
  }
  return pickableNames;
}

// The "@..." being typed: where it starts and what follows the "@". Null if there is none.
function typedMention() {
  const before = input.value.slice(0, input.selectionStart);
  const at = before.lastIndexOf("@");
  if (at < 0 || (at > 0 && !/\s/.test(before[at - 1]))) return null; // "@" must start a word
  if (mentions.some((m) => input.value.startsWith(m.text, at))) return null; // a name already picked
  const query = before.slice(at + 1);
  return query.length <= 40 ? { at, query } : null;
}

async function updateSuggestions() {
  const typed = typedMention();
  if (!typed) return hideSuggestions();
  const text = typed.query.trim().toLowerCase();

  const names = await loadPickableNames();
  let found = names.filter((n) => n.name.toLowerCase().includes(text));
  found.sort((a, b) => a.name.toLowerCase().indexOf(text) - b.name.toLowerCase().indexOf(text)); // starts with it first
  found = found.slice(0, 8);
  if (text.length >= 2) {
    const users = await getJson(`users/search?q=${encodeURIComponent(text)}`);
    found.push(...users.slice(0, 6).map((u) => ({ label: "User", name: u.name, user_id: u.user_id, kind: `User · ${u.user_id}, ${u.city}` })));
  }
  if (typedMention()?.query !== typed.query) return; // more was typed meanwhile: a newer list follows
  if (found.length === 0 && text.includes(" ")) return hideSuggestions(); // just typing on, not a name

  choices = found;
  active = 0;
  renderSuggestions();
}

function renderSuggestions() {
  suggestions.textContent = "";
  if (choices.length === 0) {
    suggestions.append(element("p", "Nothing found", "muted small-text"));
  }
  for (const [i, choice] of choices.entries()) {
    const line = element("div", "", i === active ? "suggestion active" : "suggestion");
    line.setAttribute("role", "option");
    line.append(element("span", choice.name), element("span", choice.kind, "kind"));
    line.onmousedown = (event) => {
      event.preventDefault(); // keep the cursor in the box
      pick(choice);
    };
    suggestions.append(line);
  }
  suggestions.hidden = false;
}

function hideSuggestions() {
  suggestions.hidden = true;
  choices = [];
}

// Put the picked name in the box, in place of the "@..." being typed.
function pick(choice) {
  const typed = typedMention();
  if (!typed) return;
  const text = choice.label === "User" ? `@${choice.name} (${choice.user_id})` : `@${choice.name}`;
  const after = input.value.slice(input.selectionStart);
  input.value = input.value.slice(0, typed.at) + text + " " + after.replace(/^\s+/, "");
  const cursor = typed.at + text.length + 1;
  input.setSelectionRange(cursor, cursor);
  mentions.push({ ...choice, text });
  hideSuggestions();
  renderChips();
}

// The picked names whose "@name" is still in the message, as the server expects them
function pickedNames(text) {
  return mentions.filter((m) => text.includes(m.text)).map(({ label, name, user_id }) => ({ label, name, user_id }));
}

// One chip per picked name above the box. × takes the name out of the message too.
function renderChips() {
  mentions = mentions.filter((m) => input.value.includes(m.text));
  chips.textContent = "";
  for (const mention of mentions) {
    const chip = element("span", "", "mention-chip");
    const remove = element("button", "×", "chip-remove");
    remove.type = "button";
    remove.setAttribute("aria-label", `Remove ${mention.name}`);
    remove.onclick = () => {
      input.value = input.value.replace(mention.text, "").replace(/\s{2,}/g, " ");
      renderChips();
      input.focus();
    };
    chip.append(element("strong", mention.name), document.createTextNode(` · ${mention.kind.split(" · ")[0]}`), remove);
    chips.append(chip);
  }
}

input.addEventListener("input", () => {
  updateSuggestions();
  renderChips();
});
input.addEventListener("click", updateSuggestions); // the cursor moved
input.addEventListener("blur", () => setTimeout(hideSuggestions, 150));

// With the list open: arrows move, Enter or Tab picks, Escape closes.
input.addEventListener("keydown", (event) => {
  if (suggestions.hidden || choices.length === 0) return;
  if (event.key === "ArrowDown" || event.key === "ArrowUp") {
    active = (active + (event.key === "ArrowDown" ? 1 : choices.length - 1)) % choices.length;
    renderSuggestions();
  } else if (event.key === "Enter" || event.key === "Tab") {
    pick(choices[active]);
  } else if (event.key === "Escape") {
    hideSuggestions();
  } else {
    return;
  }
  event.preventDefault(); // e.g. Enter picks a name instead of sending the message
});

// --- Sample questions: a list that opens above the message box --------------------------

function toggleSamples(open = samples.hidden) {
  samples.hidden = !open;
  samplesButton.setAttribute("aria-expanded", String(open));
}

samplesButton.onclick = () => toggleSamples();

for (const example of EXAMPLES) {
  const button = element("button", example);
  button.type = "button";
  button.onclick = () => {
    toggleSamples(false);
    sendMessage(example);
  };
  samples.append(button);
}

// Close the list on a click anywhere else, or with the Escape key.
document.addEventListener("click", (event) => {
  if (!samples.hidden && !samples.contains(event.target) && event.target !== samplesButton) toggleSamples(false);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") toggleSamples(false);
});

newChatButton.onclick = newChat;
newChat();
