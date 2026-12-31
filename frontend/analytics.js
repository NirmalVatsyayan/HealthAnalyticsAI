// The dashboards page: named collections of charts, such as "Overview", "Users" or "Engagement".
// There can be any number of them. They are listed in the sidebar; its + adds one.
//
// A chart counts users by one dimension ("Count by", e.g. age group) and can split each bar
// by a second one ("Split by", e.g. health issue): "age vs problems". Filters pick which users
// are counted. Dashboards are saved on the server (data/dashboards.json); the numbers are
// counted again every time a dashboard opens. Uses common.js, filters.js and charts.js.

const page = document.getElementById("dashboard");
const dashboardList = document.getElementById("dashboards");
let dashboards = []; // in the order they were made
let current = null; // the open dashboard
let drawn = []; // the Chart.js objects on the page, removed before drawing again

// --- Dashboards --------------------------------------------------------------------------

async function start() {
  dashboards = await getJson("dashboards");
  const fromAddress = dashboards.find((d) => d.id === location.hash.slice(1));
  openDashboard(fromAddress ?? dashboards[0]);
}

// The list in the sidebar, under "Dashboards". The open one is highlighted.
function renderDashboardList() {
  dashboardList.textContent = "";
  for (const d of dashboards) {
    const item = element("div", "", d === current ? "conversation current" : "conversation");
    const open = element("button", d.name, "open");
    open.title = d.name; // the whole name, when it is too long to fit
    if (d === current) open.setAttribute("aria-current", "page");
    open.onclick = () => d !== current && openDashboard(d);
    item.append(open);
    dashboardList.append(item);
  }
}

async function saveCurrent() {
  const saved = await postJson("dashboards", current);
  const index = dashboards.indexOf(current);
  dashboards[index] = current = saved;
  renderDashboardList();
}

async function newDashboard() {
  current = await postJson("dashboards", { name: "Untitled", charts: [] });
  dashboards.push(current);
  openDashboard(current);
  rename(); // ready to type a name
}

async function deleteDashboard() {
  if (!confirm(`Delete the dashboard "${current.name}" and its charts?`)) return;
  await deleteJson(`dashboards/${current.id}`);
  dashboards = dashboards.filter((d) => d !== current);
  if (dashboards.length === 0) dashboards = await getJson("dashboards"); // brings back "Overview"
  openDashboard(dashboards[0]);
}

// Rename the open dashboard: its name becomes a text box. Enter or a click elsewhere saves, Escape cancels.
function rename() {
  const name = page.querySelector(".dashboard-title");
  const box = element("input", "", "dashboard-title-input");
  box.value = current.name;
  box.setAttribute("aria-label", "Dashboard name");
  name.replaceWith(box);
  box.select();

  let done = false;
  const finish = async (save) => {
    if (done) return;
    done = true;
    if (save && box.value.trim() && box.value.trim() !== current.name) {
      current.name = box.value.trim();
      await saveCurrent();
    }
    openDashboard(current);
  };
  box.onkeydown = (event) => {
    if (event.key === "Enter") finish(true);
    if (event.key === "Escape") finish(false);
  };
  box.onblur = () => finish(true);
}

function openDashboard(dashboard) {
  current = dashboard;
  history.replaceState(null, "", `#${dashboard.id}`); // the address of this dashboard, for a bookmark
  renderDashboardList();
  for (const chart of drawn) chart.destroy();
  drawn = [];
  page.textContent = "";

  // The name (double-click to rename), and what can be done with this dashboard
  const name = element("h2", dashboard.name, "dashboard-title");
  name.title = "Double-click to rename";
  name.ondblclick = rename;
  const add = element("button", "+ Add chart");
  add.onclick = () => openEditor();
  const renameButton = element("button", "Rename", "secondary small");
  renameButton.onclick = rename;
  const remove = element("button", "Delete", "secondary small");
  remove.onclick = deleteDashboard;
  const header = element("div", "", "page-header");
  header.append(name, renameButton, remove, add);

  const grid = element("div", "", "chart-grid");
  for (const chart of dashboard.charts) grid.append(chartCard(chart));
  if (dashboard.charts.length === 0) grid.append(element("p", "No charts yet. Click + Add chart.", "muted"));
  page.append(header, grid);
}

// --- One chart on the dashboard ----------------------------------------------------------

// A chart is half the width (1 of the 2 columns) or the full width. Without a choice, wide
// charts (heat maps, tables, lines over time) get the full width and the others half.
const FULL_WIDTH_TYPES = new Set(["heatmap", "table", "line"]);
function chartWidth(chart) {
  return chart.width ?? (FULL_WIDTH_TYPES.has(chart.chart_type) ? "full" : "half");
}

function chartCard(chart) {
  const card = element("section", "", `chart-card ${chartWidth(chart) === "full" ? "wide" : ""}`);
  const title = element("h3", chart.title);
  const edit = element("button", "Edit", "secondary small");
  edit.onclick = () => openEditor(chart);
  const remove = element("button", "Remove", "secondary small");
  remove.onclick = async () => {
    if (!confirm(`Remove the chart "${chart.title}"?`)) return;
    current.charts = current.charts.filter((c) => c !== chart);
    await saveCurrent();
    openDashboard(current);
  };
  const head = element("div", "", "card-head");
  head.append(title, fullScreenButton(card), edit, remove);

  const body = element("div", "Counting…", "chart-body muted");
  card.append(head, element("p", describeFilters(chart.filters), "filter-summary"), body);
  showChart(body, chart).then((data) => {
    if (data) card.append(dataSection(chart, data));
  });
  return card;
}

// Shows one chart card on the whole screen. The card first covers the browser window
// (the class "maximized"), then also asks for the browser's full-screen mode. If the browser
// refuses that, the card still covers the window. Escape, or the same button, brings it back.
// Chart.js notices the bigger space and redraws.
function fullScreenButton(card) {
  const button = element("button", "Full screen", "secondary small");
  button.title = "Show this chart on the whole screen";
  button.onclick = () => (card.classList.contains("maximized") ? restore(card) : maximize(card));
  card.fullScreenButton = button;
  return button;
}

function maximize(card) {
  card.classList.add("maximized");
  card.fullScreenButton.textContent = "Exit full screen";
  card.requestFullscreen?.().catch(() => {}); // refused: the card still covers the window
}

function restore(card) {
  card.classList.remove("maximized");
  card.fullScreenButton.textContent = "Full screen";
  if (document.fullscreenElement) document.exitFullscreen();
}

// Escape leaves full-screen mode by itself; then the card goes back too.
document.addEventListener("fullscreenchange", () => {
  if (!document.fullscreenElement) document.querySelectorAll(".chart-card.maximized").forEach(restore);
});
document.addEventListener("keydown", (event) => {
  if (event.key === "Escape") document.querySelectorAll(".chart-card.maximized").forEach(restore);
});

// Count the numbers for a chart and draw it. Returns the numbers, or null after an error.
async function showChart(container, chart) {
  try {
    const data = await chartData(chart);
    container.classList.remove("muted");
    const drawnChart = drawChart(container, chart, data);
    if (drawnChart) drawn.push(drawnChart);
    return data;
  } catch (error) {
    container.textContent = error.message;
    container.classList.add("error");
    return null;
  }
}

async function chartData(chart) {
  if (chart.chart_type === "number") {
    const result = await postJson("users/count", chart.filters);
    return { total_users: result.users, cypher: result.cypher, parameters: {} };
  }
  const split = NO_SPLIT.has(chart.chart_type) ? null : chart.split;
  return postJson("analytics/chart", { x: chart.x, split, filters: chart.filters, top: chart.top });
}

// "Data and query": the numbers as a table, and the Cypher query that counted them.
function dataSection(chart, data) {
  const details = element("details", "", "data-section");
  details.append(element("summary", "Data and query"));
  if (data.x_values?.length > 0 && chart.chart_type !== "table") details.append(plainTable(chartTable(chart, data), chart));
  if (data.split_label) {
    details.append(element("p", "A user can be counted in several parts of a bar, for example once per health issue.", "muted"));
  }
  details.append(querySection("The Cypher query", data.cypher, data.parameters));
  return details;
}

// --- The chart editor: a modal window, with the settings on the left and the chart on the right ---

const editor = document.getElementById("editor"); // a <dialog>: showModal() opens it over the page
let closeEditor = () => editor.close();

// Escape closes an open filter list first, and the editor only when no list is open.
// filters.js closes the list on the same key press, before the dialog's "cancel" event comes,
// so whether a list was open is noted first: a "capture" listener runs before the others.
let listWasOpen = false;
editor.addEventListener(
  "keydown",
  (event) => {
    if (event.key === "Escape") listWasOpen = Boolean(editor.querySelector("details.picker[open]"));
  },
  { capture: true },
);
editor.addEventListener("cancel", (event) => {
  if (listWasOpen) event.preventDefault();
  listWasOpen = false;
});
editor.addEventListener("close", () => closeEditor());

async function openEditor(chart = null) {
  const options = await loadOptions();
  const draft = structuredClone(chart ?? { title: "", chart_type: "heatmap", x: "age_group", split: "health_issue", filters: {}, top: null, percent: false });
  editor.textContent = "";

  const dimensions = options.dimensions.map((d) => [d.key, d.label]);
  const title = element("input");
  title.placeholder = "Title, e.g. Age vs health issues";
  title.value = draft.title;
  const type = select(CHART_TYPES);
  type.value = draft.chart_type;
  const x = select(dimensions);
  x.value = draft.x;
  const split = select([["", "(nothing)"], ...dimensions]);
  split.value = draft.split ?? "";
  const top = select([["", "all"], ["5", "5"], ["10", "10"], ["20", "20"]]);
  top.value = draft.top ?? "";
  const width = select([["half", "Half: 1 column"], ["full", "Full: 2 columns"]]);
  width.value = chartWidth(draft);
  let widthChosen = Boolean(draft.width); // until it is chosen, it follows the chart type
  width.addEventListener("input", () => (widthChosen = true));
  const asPercent = element("input");
  asPercent.type = "checkbox";
  asPercent.checked = draft.percent;

  const settings = element("div", "", "editor-fields");
  settings.append(
    field("Title", title),
    field("Chart", type),
    field("Count by", x),
    field("Split by", split),
    field("Only the biggest", top),
    field("Width on the dashboard", width),
    labelled("Show as % of users", asPercent),
  );
  const filtersBox = element("div");
  const preview = element("div", "", "chart-body");
  const save = element("button", chart ? "Save chart" : "Add to dashboard");
  const cancel = element("button", "Cancel", "secondary");
  const close = element("button", "×", "close-button");
  close.type = cancel.type = save.type = "button";
  close.setAttribute("aria-label", "Close");

  // Top: the title and ×. Middle: the settings and filters (left), the chart (right). Bottom: the buttons.
  const header = element("div", "", "dialog-head");
  header.append(element("h2", chart ? "Edit chart" : "New chart"), close);
  const left = element("div", "", "dialog-left");
  left.append(element("h3", "Chart"), settings, element("h3", "Which users"), filtersBox);
  const right = element("div", "", "dialog-right");
  right.append(preview);
  const middle = element("div", "", "dialog-body");
  middle.append(left, right);
  const bottom = element("div", "", "dialog-foot");
  bottom.append(cancel, save);
  editor.append(header, middle, bottom);
  editor.showModal();
  title.focus();

  // Read the form into the draft, and redraw the preview (after a short pause in typing).
  let previewChart = null;
  let timer = null;
  const update = () => {
    draft.title = title.value.trim();
    draft.chart_type = type.value;
    draft.x = x.value;
    draft.split = split.value || null;
    draft.top = top.value ? Number(top.value) : null;
    if (!widthChosen) width.value = chartWidth({ chart_type: type.value });
    draft.width = width.value;
    draft.percent = asPercent.checked;
    draft.filters = filters.value;
    x.disabled = type.value === "number";
    split.disabled = NO_SPLIT.has(type.value);
    if (NEEDS_SPLIT.has(type.value) && !split.value) split.value = "gender";
    clearTimeout(timer);
    timer = setTimeout(async () => {
      previewChart?.destroy();
      previewChart = null;
      preview.textContent = "Counting…";
      try {
        const data = await chartData(draft);
        previewChart = drawChart(preview, draft, data);
      } catch (error) {
        preview.textContent = error.message;
      }
    }, 400);
  };
  const filters = new FilterForm(filtersBox, update);
  await filters.ready;
  filters.value = draft.filters; // this also draws the first preview
  settings.oninput = update;

  // Closing, in any way (×, Cancel, Escape, Save), removes the preview chart.
  closeEditor = () => {
    clearTimeout(timer);
    previewChart?.destroy();
    previewChart = null;
    if (editor.open) editor.close();
  };
  cancel.onclick = close.onclick = closeEditor;
  save.onclick = async () => {
    update();
    if (!draft.title) draft.title = defaultTitle(draft, options);
    if (chart) Object.assign(chart, draft);
    else current.charts.push(draft);
    closeEditor();
    await saveCurrent();
    openDashboard(current);
  };
}

function defaultTitle(chart, options) {
  const label = (key) => options.dimensions.find((d) => d.key === key)?.label ?? key;
  if (chart.chart_type === "number") return "Users";
  return chart.split && !NO_SPLIT.has(chart.chart_type) ? `${label(chart.x)} vs ${label(chart.split).toLowerCase()}` : `Users by ${label(chart.x).toLowerCase()}`;
}

document.getElementById("new-dashboard").onclick = newDashboard;
start();
