// Draws a graph (circles and arrows) with vis-network, as in the Neo4j browser.
// Used by the chat ("Show the graph") and by the graph explorer.

// Colours per label, the same as the Neo4j browser uses by default.
const LABEL_COLORS = {
  User: "#4C8EDA",
  HealthIssue: "#F16667",
  HealthGroup: "#C990C0",
  Profession: "#F79767",
  Goal: "#FFC454",
  Language: "#57C7E3",
  City: "#8DCC93",
  State: "#569480",
  Country: "#D9C8AE",
};
const OTHER_COLOR = "#A5ABB6";
const ANSWER_COLOR = "#003e50"; // the circle or arrow the answer comes from

// Draws the nodes and relationships with vis-network (loaded by the page's HTML).
// Click a circle or an arrow to see its properties, as in the Neo4j browser.
// notes: extra lines of text for the legend, e.g. "Showing 50 of 386 users".
function graphPanel(graph, notes = []) {
  const panel = element("div", "", "graph-panel");
  const legend = element("div", "", "legend");
  const canvas = element("div", "", "graph-canvas");
  const zoomButtons = element("div", "", "zoom-buttons");
  const stage = element("div", "", "graph-stage"); // the picture, with the zoom buttons on top of it
  stage.append(canvas, zoomButtons);
  const info = element("div", "", "graph-info"); // the details of what was clicked
  panel.append(legend, stage, info);

  // The legend: one coloured chip per label, with the number of nodes.
  const counts = {};
  for (const node of graph.nodes) counts[node.labels[0]] = (counts[node.labels[0]] || 0) + 1;
  for (const [label, count] of Object.entries(counts)) {
    const chip = element("span", `${label} (${count})`, "chip");
    chip.style.background = LABEL_COLORS[label] ?? OTHER_COLOR;
    legend.append(chip);
  }
  const highlight = new Set(graph.highlight);
  if (highlight.size > 0) legend.append(element("span", "Dark outline: where the answer comes from", "answer-key"));
  if (graph.cut_off) legend.append(element("span", "Only the first 300 nodes are shown.", "muted"));
  for (const note of notes) legend.append(element("span", note, "muted"));

  const nodes = graph.nodes.map((node) => ({
    id: node.id,
    label: shorten(caption(node), 14),
    color: { background: LABEL_COLORS[node.labels[0]] ?? OTHER_COLOR, border: highlight.has(node.id) ? ANSWER_COLOR : "#ffffff" },
    borderWidth: highlight.has(node.id) ? 5 : 2,
    title: hoverCard(node.labels.join(", "), [node.properties]), // shown when the mouse is over the circle
    data: node,
  }));

  // Several arrows of the same type between the same two nodes become one arrow,
  // labelled for example "HAS_HEALTH_ISSUE ×2", so they do not lie on top of each other.
  const grouped = new Map();
  for (const rel of graph.relationships) {
    const key = `${rel.start}|${rel.end}|${rel.type}`;
    if (!grouped.has(key)) grouped.set(key, []);
    grouped.get(key).push(rel);
  }
  const edges = [...grouped.values()].map((rels) => {
    const isAnswer = rels.some((rel) => highlight.has(rel.id));
    const label = rels.length > 1 ? `${rels[0].type} ×${rels.length}` : [rels[0].type, edgeNumbers(rels[0])].filter(Boolean).join("\n");
    return {
      id: rels[0].id,
      from: rels[0].start,
      to: rels[0].end,
      label,
      title: hoverCard(rels[0].type, rels.map((rel) => rel.properties)), // shown when the mouse is over the arrow
      data: rels,
      ...(isAnswer && { color: { color: ANSWER_COLOR }, width: 3, font: { color: ANSWER_COLOR, size: 11 } }),
    };
  });

  const network = new vis.Network(
    canvas,
    { nodes, edges },
    {
      nodes: {
        shape: "circle",
        widthConstraint: { minimum: 56, maximum: 56 },
        font: { size: 11, color: "#ffffff" },
        borderWidth: 2,
      },
      edges: {
        arrows: { to: { enabled: true, scaleFactor: 0.6 } },
        hoverWidth: 2, // the arrow under the mouse gets thicker, so it is clear which one the card is about
        color: { color: "#A5ABB6", highlight: "#1575cc" },
        font: { size: 9, color: "#66706b", strokeWidth: 3, align: "horizontal" }, // labels stay level, easy to read
        smooth: { type: "curvedCW", roundness: 0.15 }, // two arrows between the same circles bend apart
      },
      // The circles push each other apart and the arrows pull them together, until they settle.
      physics: {
        solver: "forceAtlas2Based",
        forceAtlas2Based: { gravitationalConstant: -90, springLength: 120, avoidOverlap: 1 },
        stabilization: { iterations: 200 },
      },
      interaction: { hover: true, tooltipDelay: 100 }, // the hover card appears after 0.1 s
    },
  );

  // Zoom buttons: + and − change the size by a step, ⤢ fits the whole graph in view again.
  const zoom = (factor) =>
    network.moveTo({ scale: network.getScale() * factor, animation: { duration: 200, easingFunction: "easeInOutQuad" } });
  const buttons = [
    ["+", "Zoom in", () => zoom(1.3)],
    ["−", "Zoom out", () => zoom(1 / 1.3)],
    ["⤢", "Show the whole graph", () => network.fit({ animation: { duration: 300, easingFunction: "easeInOutQuad" } })],
  ];
  for (const [symbol, label, action] of buttons) {
    const button = element("button", symbol);
    button.type = "button";
    button.title = label;
    button.setAttribute("aria-label", label);
    button.onclick = action;
    zoomButtons.append(button);
  }

  const showNode = (id) => {
    const node = nodes.find((n) => n.id === id).data;
    showDetails(info, node.labels.join(", "), [node.properties]);
  };
  const showEdge = (id) => {
    const rels = edges.find((e) => e.id === id).data;
    showDetails(info, rels[0].type, rels.map((rel) => rel.properties));
  };

  network.on("click", (click) => {
    if (click.nodes.length > 0) showNode(click.nodes[0]);
    else if (click.edges.length > 0) showEdge(click.edges[0]);
  });

  // Start by showing the details of where the answer comes from, if the query marked it.
  const answerEdge = edges.find((edge) => edge.data.some((rel) => highlight.has(rel.id)));
  const answerNode = nodes.find((node) => highlight.has(node.id));
  if (answerEdge) showEdge(answerEdge.id);
  else if (answerNode) showNode(answerNode.id);
  return panel;
}

// The details worth seeing without a click, shown under the arrow's type.
// Example: a HAS_HEALTH_ISSUE arrow gets "severe, active", a WORKS_AS arrow to "Other" gets "Doctor".
function edgeNumbers(rel) {
  const p = rel.properties;
  if (rel.type === "HAS_HEALTH_ISSUE") return [p.severity, p.status].filter(Boolean).join(", ");
  if (rel.type === "WORKS_AS" && p.description) return p.description;
  return "";
}

// The caption inside a circle: the name (for a user, the first name and the user id).
function caption(node) {
  const p = node.properties;
  if (p.user_id) return `${p.name.split(" ")[0]} ${p.user_id}`;
  return String(p.name ?? node.labels[0] ?? "?");
}

// The card that appears when the mouse is over a circle or an arrow: its type, then every
// property as "name  value". A merged arrow ("×3") shows each of its relationships.
function hoverCard(title, propertyList) {
  const card = element("div", "", "hover-card");
  card.append(element("strong", title));
  const filled = propertyList.filter((properties) => Object.keys(properties).length > 0);
  if (filled.length === 0) card.append(element("p", "No properties", "muted"));
  for (const properties of filled.slice(0, 5)) {
    const table = element("table");
    for (const [key, value] of Object.entries(properties).sort(([a], [b]) => a.localeCompare(b))) {
      const row = table.insertRow();
      row.append(element("th", key), element("td", Array.isArray(value) ? value.join(", ") : String(value)));
    }
    card.append(table);
  }
  if (filled.length > 5) card.append(element("p", `and ${filled.length - 5} more`, "muted"));
  return card;
}

// The properties of what was clicked, as a small table. A merged arrow has several rows.
function showDetails(info, title, propertyList) {
  info.textContent = "";
  info.append(element("strong", title));
  const rows = propertyList.filter((properties) => Object.keys(properties).length > 0);
  if (rows.length > 0) info.append(rowsTable(rows));
}
