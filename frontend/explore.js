// The graph explorer: pick users with filters, choose what to draw around them, and see the graph.
// See backend/explore.py. Uses common.js, filters.js and graph.js.

const SHOW = [
  ["city", "City and state"],
  ["language", "Language"],
  ["profession", "Profession"],
  ["health_issues", "Health issues"],
  ["health_groups", "Health issue groups"],
  ["goals", "Goals"],
  ["referrals", "Referrals between them"],
];
const SHOWN_AT_START = ["city", "health_issues"];

const page = document.getElementById("explore");
const who = stepCard(1, "Which users");
const filters = new FilterForm(who.body, () => {}, who.head);

const showBox = element("div", "", "show-choices");
const showChecks = SHOW.map(([key, label]) => {
  const checkbox = element("input");
  checkbox.type = "checkbox";
  checkbox.value = key;
  checkbox.checked = SHOWN_AT_START.includes(key);
  const option = element("label", "", "choice");
  option.append(checkbox, document.createTextNode(" " + label));
  showBox.append(option);
  return checkbox;
});
const limit = select([["25", "25 users"], ["50", "50 users"], ["100", "100 users"], ["150", "150 users"]]);
limit.value = "50";
const drawButton = element("button", "Draw the graph");
const controls = element("div", "", "draw-controls");
controls.append(labelled("At most", limit), drawButton);
const result = element("div", "", "explore-result");

const what = stepCard(2, "What to draw around each user");
what.body.append(showBox, controls);
page.append(element("h2", "Graph explorer"), who.card, what.card, result);

drawButton.onclick = async () => {
  drawButton.disabled = true;
  result.textContent = "Drawing…";
  try {
    const graph = await postJson("explore", {
      filters: filters.value,
      show: showChecks.filter((c) => c.checked).map((c) => c.value),
      limit: Number(limit.value),
    });
    result.textContent = "";
    if (graph.matching_users === 0) {
      result.append(element("p", "No users match these filters.", "muted"));
    } else {
      const drawnAll = graph.drawn_users >= graph.matching_users;
      const note = drawnAll
        ? `${graph.matching_users} ${graph.matching_users === 1 ? "user" : "users"}`
        : `${graph.drawn_users} of ${graph.matching_users} users`;
      result.append(graphPanel(graph, [note]), querySection("The Cypher query", graph.cypher));
    }
  } catch (error) {
    result.textContent = error.message;
    result.className = "explore-result error";
  }
  drawButton.disabled = false;
};
