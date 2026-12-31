// Draws one chart from the numbers of /analytics/chart (see backend/analytics.py).
// Bars, lines and pies use Chart.js (loaded in analytics.html); the heat map, table and single
// number are plain HTML. Uses common.js.
//
// Colours: 8 colours in a fixed order, chosen so that neighbours stay apart for colour-blind
// readers too. A chart with more than 8 series shows the 7 biggest and adds the rest up as
// "Other". The heat map uses one blue, from light (few users) to dark (many).

const SERIES_COLORS = ["#257de0", "#f47230", "#00b894", "#f2a600", "#ee7fac", "#008a17", "#6a4ce2", "#ec4647"];
const OTHER_COLOR_SERIES = "#a5abb6";
const HEAT_COLORS = ["#eef5fe", "#cce3fd", "#9dc8f7", "#6aabf1", "#338ced", "#2370cd", "#1757ac", "#0e3d7e"];
const GRID_COLOR = "#e8eeec";

// Chart.js draws its own text: give it the page's font and text colour.
Chart.defaults.font.family = "Inter, Hind, system-ui, sans-serif";
Chart.defaults.color = "#4c545c";

const CHART_TYPES = [
  ["bar", "Bars"],
  ["stacked", "Stacked bars"],
  ["grouped", "Bars side by side"],
  ["line", "Line"],
  ["pie", "Pie"],
  ["heatmap", "Heat map (table with colours)"],
  ["table", "Table"],
  ["number", "One number"],
];
const NEEDS_SPLIT = new Set(["stacked", "grouped", "heatmap"]); // these compare a second dimension
const NO_SPLIT = new Set(["pie", "number"]);

// Draws into container. Returns the Chart.js object (to remove it later), or null.
function drawChart(container, chart, data) {
  container.textContent = "";
  if (chart.chart_type === "number") {
    container.append(element("div", data.total_users.toLocaleString(), "number-tile"));
    container.append(element("p", data.total_users === 1 ? "user" : "users", "muted center"));
    return null;
  }
  if (data.x_values.length === 0) {
    container.append(element("p", "No users match these filters.", "muted"));
    return null;
  }
  const table = chartTable(chart, data);
  if (chart.chart_type === "heatmap" || chart.chart_type === "table") {
    container.append(chart.chart_type === "heatmap" ? heatMap(table, chart) : plainTable(table, chart));
    return null;
  }

  const canvas = element("canvas");
  const box = element("div", "", "chart-canvas");
  const config = chartJsConfig(chart, data);
  if (config.options?.indexAxis === "y") {
    // Bars lying down need room for every name: about 26 pixels per bar (more with several series).
    const series = chart.chart_type === "grouped" ? config.data.datasets.length : 1;
    box.style.height = `${Math.max(300, 90 + table.length * Math.max(26, 12 * series))}px`;
  }
  box.append(canvas);
  container.append(box);
  return new Chart(canvas, config);
}

// The numbers as rows: [{ x, values: { series: value } }], in percent if the chart asks for it.
// Without a split there is one series, "Users": the number of users per x value (x_totals).
//
// What "%" means:
// - stacked bars: the share of the bar, so every bar adds up to 100%
// - other split charts: the share of the users in that group. These need not add up to 100%,
//   because a user with two health issues is counted for both.
// - without a split: the share of all matching users
function chartTable(chart, data) {
  const split = Boolean(data.split_label) && !NO_SPLIT.has(chart.chart_type);
  return data.x_values.map((x) => {
    const values = {};
    if (split) {
      const barTotal = data.split_values.reduce((sum, s) => sum + data.counts[x][s], 0);
      const whole = chart.chart_type === "stacked" ? barTotal : data.x_totals[x];
      for (const s of data.split_values) {
        values[s] = chart.percent ? percent(data.counts[x][s], whole) : data.counts[x][s];
      }
    } else {
      values.Users = chart.percent ? percent(data.x_totals[x], data.total_users) : data.x_totals[x];
    }
    return { x, values };
  });
}

function percent(part, whole) {
  return whole ? Math.round((1000 * part) / whole) / 10 : 0;
}

// The series of a chart, biggest first: at most 8, the rest added up as "Other".
function foldSeries(table) {
  const totals = {};
  for (const row of table) for (const [s, v] of Object.entries(row.values)) totals[s] = (totals[s] || 0) + v;
  const names = Object.keys(totals).sort((a, b) => totals[b] - totals[a]);
  if (names.length <= SERIES_COLORS.length) return { names, other: [] };
  return { names: names.slice(0, SERIES_COLORS.length - 1), other: names.slice(SERIES_COLORS.length - 1) };
}

function chartJsConfig(chart, data) {
  const table = chartTable(chart, data);
  const { names, other } = foldSeries(table);
  const unit = chart.percent ? "%" : "";
  const datasets = names.map((name, i) => ({
    label: name,
    data: table.map((row) => row.values[name]),
    backgroundColor: SERIES_COLORS[i],
    borderColor: SERIES_COLORS[i],
  }));
  if (other.length > 0) {
    datasets.push({
      label: `Other (${other.length})`,
      data: table.map((row) => other.reduce((sum, name) => sum + row.values[name], 0)),
      backgroundColor: OTHER_COLOR_SERIES,
      borderColor: OTHER_COLOR_SERIES,
    });
  }

  if (chart.chart_type === "pie") {
    // One slice per x value: fold the x values instead of the series.
    const slices = table.map((row) => ({ name: row.x, value: row.values.Users }));
    const kept = slices.slice(0, SERIES_COLORS.length - (slices.length > SERIES_COLORS.length ? 1 : 0));
    const rest = slices.slice(kept.length);
    if (rest.length > 0) kept.push({ name: `Other (${rest.length})`, value: rest.reduce((s, r) => s + r.value, 0) });
    return {
      type: "pie",
      data: {
        labels: kept.map((s) => s.name),
        datasets: [{
          data: kept.map((s) => s.value),
          backgroundColor: kept.map((s, i) => (rest.length > 0 && i === kept.length - 1 ? OTHER_COLOR_SERIES : SERIES_COLORS[i])),
          borderColor: "#ffffff",
          borderWidth: 2, // a thin white gap between slices
        }],
      },  // fmt: skip
      options: { maintainAspectRatio: false, plugins: { legend: { position: "right" }, tooltip: tooltip(unit) } },
    };
  }

  const line = chart.chart_type === "line";
  for (const dataset of datasets) {
    Object.assign(dataset, line
      ? { borderWidth: 2, pointRadius: 4, pointHoverRadius: 6, tension: 0, fill: false }
      : { borderRadius: 4, borderColor: "#ffffff", borderWidth: 1, maxBarThickness: 36 });  // fmt: skip
  }
  const stacked = chart.chart_type === "stacked";
  // Named groups (states, professions) read best as bars lying down, with the names on the left.
  // Groups with their own order (age, month) stand up, read from left to right.
  const sideways = !line && !data.x_ordered;
  const valueTitle = !chart.percent
    ? "Users"
    : stacked
      ? "% of the bar"
      : data.split_label
        ? "% of the users in each group"
        : "% of all users";
  const groupAxis = {
    stacked,
    grid: { display: false },
    title: { display: true, text: data.x_label },
    ticks: { autoSkip: !sideways }, // lying down, every bar keeps its name
  };
  const valueAxis = { stacked, beginAtZero: true, grid: { color: GRID_COLOR }, title: { display: true, text: valueTitle } };
  if (stacked && chart.percent) valueAxis.max = 100;
  return {
    type: line ? "line" : "bar",
    data: { labels: table.map((row) => row.x), datasets },
    options: {
      indexAxis: sideways ? "y" : "x",
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false, axis: sideways ? "y" : "x" }, // hovering over a bar shows all its numbers
      scales: sideways ? { y: groupAxis, x: valueAxis } : { x: groupAxis, y: valueAxis },
      plugins: { legend: { display: datasets.length > 1, position: "bottom" }, tooltip: tooltip(unit) },
    },
  };
}

function tooltip(unit) {
  return { callbacks: { label: (item) => ` ${item.dataset.label || item.label}: ${item.formattedValue}${unit}` } };
}

// A table whose cells are coloured by their number: good for "age vs health issue", where a
// bar chart would need 20 colours.
function heatMap(table, chart) {
  const series = Object.keys(table[0].values);
  // "None" and "Not given" are usually much bigger than the rest, and would make every other
  // cell look pale. So they get no colour, and the colours are scaled to the other cells.
  const isEmptyGroup = (name) => name === "None" || name === "Not given";
  const coloured = table.filter((row) => !isEmptyGroup(row.x)).flatMap((row) =>
    Object.entries(row.values).filter(([s]) => !isEmptyGroup(s)).map(([, v]) => v));  // fmt: skip
  const max = Math.max(1, ...coloured);
  const grid = element("table", "", "heatmap");
  const head = grid.createTHead().insertRow();
  head.append(element("th", ""));
  for (const s of series) head.append(element("th", s));
  const body = grid.createTBody();
  for (const row of table) {
    const line = body.insertRow();
    line.append(element("th", row.x));
    for (const s of series) {
      const value = row.values[s];
      const step = Math.min(HEAT_COLORS.length - 1, Math.floor((value / max) * HEAT_COLORS.length));
      const cell = line.insertCell();
      cell.textContent = chart.percent ? `${value}%` : value.toLocaleString();
      if (!isEmptyGroup(s) && !isEmptyGroup(row.x)) {
        cell.style.background = HEAT_COLORS[step];
        cell.style.color = step >= 4 ? "#ffffff" : "#1f2522";
      }
      cell.title = `${row.x}, ${s}: ${cell.textContent}`;
    }
  }
  const box = element("div", "", "table-box tall");
  box.append(grid);
  return box;
}

// The same numbers as plain rows, for the "Table" chart type and the "Data" section of every chart
function plainTable(table, chart) {
  const unit = chart.percent ? "%" : "";
  return rowsTable(table.map((row) => ({ "": row.x, ...Object.fromEntries(Object.entries(row.values).map(([k, v]) => [k, `${v}${unit}`])) })));
}
