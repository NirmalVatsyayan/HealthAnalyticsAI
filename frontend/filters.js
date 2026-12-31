// The filter form shared by the analytics, notifications and graph explorer pages.
//
// It picks a group of users, for example "women aged 25 to 35 in Pune with back pain", and
// shows how many users match. The server turns the filters into a Cypher query, see
// backend/filters.py. Uses common.js.

// Filters with a list of choices: [key, label]. The keys are the fields of Filters in backend/filters.py.
const CHOICE_FILTERS = [
  ["cities", "City"],
  ["states", "State"],
  ["countries", "Country"],
  ["genders", "Gender"],
  ["languages", "Language"],
  ["professions", "Profession"],
  ["health_issues", "Health issue"],
  ["health_groups", "Health issue group"],
  ["severities", "Severity"],
  ["goals", "Goal"],
];

// The choices come from the graph. They are loaded once and shared by every form on the page.
let optionsRequest = null;
function loadOptions() {
  optionsRequest ??= getJson("options");
  return optionsRequest;
}

class FilterForm {
  // container: where the form goes. onChange(filters) is called after every change.
  // statusContainer: where "252 users match" and "Clear filters" go, for example the header of
  // a card. Without it, they go under the form.
  constructor(container, onChange = () => {}, statusContainer = null) {
    this.container = container;
    this.onChange = onChange;
    this.pickers = {}; // key -> { checkboxes, summary }

    this.count = element("span", "", "match-count");
    const clear = element("button", "Clear filters", "link-button");
    clear.type = "button";
    clear.onclick = () => (this.value = {});
    this.status = element("div", "", "filter-status");
    this.status.append(this.count, clear);
    (statusContainer ?? container).append(this.status);

    this.ready = this.build();
  }

  async build() {
    const options = await loadOptions();

    const pickers = { user_ids: this.userPicker() };
    for (const [key, label] of CHOICE_FILTERS) pickers[key] = this.picker(key, label, options[key]);
    this.match = select([["any", "any of them"], ["all", "all of them"]]);
    this.match.title = "With several health issues: users with any of them, or with all of them";
    pickers.health_issues.querySelector(".choices").prepend(labelled("Users with", this.match));

    this.ageMin = numberInput("from");
    this.ageMax = numberInput("to");
    this.joinedFrom = dateInput();
    this.joinedTo = dateInput();

    // The filters in rows, each with a label on the left.
    const rows = [
      ["Who", pickers.user_ids, pickers.genders, group("Age", this.ageMin, this.ageMax), pickers.languages],
      ["Where", pickers.cities, pickers.states, pickers.countries],
      ["Health", pickers.health_issues, pickers.health_groups, pickers.severities],
      ["Work and goals", pickers.professions, pickers.goals],
      ["Joined", group("From", this.joinedFrom, element("span", "to"), this.joinedTo)],
    ];
    const form = element("div", "", "filter-form");
    for (const [label, ...items] of rows) {
      const row = element("div", "", "filter-row");
      const itemsBox = element("div", "", "filter-row-items");
      itemsBox.append(...items);
      row.append(element("span", label, "filter-row-label"), itemsBox);
      form.append(row);
    }

    form.oninput = () => this.changed();
    // The status stays where the constructor put it: in front of the form, if it shares the container.
    this.container.append(form);
    if (this.status.parentElement === this.container) this.container.append(this.status);
    this.changed();
  }

  // One filter: a button that opens a list of checkboxes, with a search box for long lists.
  picker(key, label, choices) {
    const box = element("details", "", "picker");
    box.dataset.key = key;
    const summary = element("summary", "");
    const list = element("div", "", "choices");
    if (choices.length > 12) {
      const search = element("input", "", "search");
      search.placeholder = `Search ${label.toLowerCase()}`;
      search.oninput = (event) => {
        event.stopPropagation(); // typing in the search box is not a filter change
        for (const option of list.querySelectorAll("label.choice")) {
          option.hidden = !option.textContent.toLowerCase().includes(search.value.toLowerCase());
        }
      };
      list.append(search);
    }
    list.append(this.selectButtons(() => checkboxes.filter((c) => !c.closest("label").hidden)));
    const checkboxes = choices.map((choice) => {
      const checkbox = element("input");
      checkbox.type = "checkbox";
      checkbox.value = choice;
      const option = element("label", "", "choice");
      option.append(checkbox, document.createTextNode(" " + choice));
      list.append(option);
      return checkbox;
    });
    box.append(summary, list);
    // Only one list is open at a time: opening this one closes the others.
    box.addEventListener("toggle", () => {
      if (!box.open) return;
      for (const other of document.querySelectorAll("details.picker[open]")) if (other !== box) other.open = false;
    });
    this.pickers[key] = { checkboxes, summary, label };
    return box;
  }

  // The "User" filter: particular users. There are too many users for a list of checkboxes,
  // so it has a search box instead: type a name, a user id or a mobile number.
  userPicker() {
    const box = element("details", "", "picker");
    box.dataset.key = "user_ids";
    this.userSummary = element("summary", "");
    const list = element("div", "", "choices users");
    const search = element("input", "", "search");
    search.placeholder = "Name, user id or mobile number";
    const results = element("div");
    // "Select all" ticks the users shown (the chosen ones and the search results).
    list.append(search, this.selectButtons(() => [...results.querySelectorAll("input[type=checkbox]")]), results);
    box.append(this.userSummary, list);
    this.users = new Map(); // the chosen users: user id -> "Ritu Kumar (U00042, Kolkata)"

    // The chosen users first, then what the search found.
    this.showUsers = (found = []) => {
      results.textContent = "";
      const rows = [...this.users.entries()].map(([id, text]) => ({ id, text }));
      for (const user of found) {
        if (!this.users.has(user.user_id)) rows.push({ id: user.user_id, text: `${user.name} (${user.user_id}, ${user.city})` });
      }
      for (const { id, text } of rows) {
        const checkbox = element("input");
        checkbox.type = "checkbox";
        checkbox.checked = this.users.has(id);
        // "input" on the checkbox runs before the form's oninput, so the filters are up to date there.
        checkbox.addEventListener("input", () => (checkbox.checked ? this.users.set(id, text) : this.users.delete(id)));
        const option = element("label", "", "choice");
        option.append(checkbox, document.createTextNode(" " + text));
        results.append(option);
      }
      if (rows.length === 0) {
        const hint = search.value.trim().length >= 2 ? "No user found." : "Type at least 2 letters or digits.";
        results.append(element("p", hint, "muted small-text"));
      }
    };

    let timer = null;
    search.oninput = (event) => {
      event.stopPropagation(); // typing in the search box is not a filter change
      clearTimeout(timer);
      timer = setTimeout(async () => {
        this.showUsers(await getJson(`users/search?q=${encodeURIComponent(search.value)}`));
      }, 250);
    };
    this.showUsers();
    return box;
  }

  // "Select all" and "Clear" at the top of a list. visibleCheckboxes() returns the checkboxes
  // to change: in a list with a search box, only the ones the search shows.
  selectButtons(visibleCheckboxes) {
    const row = element("div", "", "choice-actions");
    for (const [text, checked] of [["Select all", true], ["Clear", false]]) {
      const button = element("button", text, "link-button");
      button.type = "button";
      button.onclick = () => {
        for (const checkbox of visibleCheckboxes()) {
          if (checkbox.checked === checked) continue;
          checkbox.checked = checked;
          checkbox.dispatchEvent(new Event("input")); // lets the User filter update its list of chosen users
        }
        this.changed();
      };
      row.append(button);
    }
    return row;
  }

  // The filters, in the shape the server expects (see Filters in backend/filters.py)
  get value() {
    const filters = {};
    if (this.users.size > 0) filters.user_ids = [...this.users.keys()];
    for (const [key, { checkboxes }] of Object.entries(this.pickers)) {
      const chosen = checkboxes.filter((c) => c.checked).map((c) => c.value);
      if (chosen.length > 0) filters[key] = chosen;
    }
    if (filters.health_issues?.length > 1) filters.health_issue_match = this.match.value;
    if (this.ageMin.value !== "") filters.age_min = Number(this.ageMin.value);
    if (this.ageMax.value !== "") filters.age_max = Number(this.ageMax.value);
    if (this.joinedFrom.value) filters.joined_from = this.joinedFrom.value;
    if (this.joinedTo.value) filters.joined_to = this.joinedTo.value;
    return filters;
  }

  set value(filters) {
    // A saved chart or campaign keeps only the user ids, so those are shown as they are.
    this.users = new Map((filters.user_ids ?? []).map((id) => [id, id]));
    this.showUsers();
    for (const [key, { checkboxes }] of Object.entries(this.pickers)) {
      for (const checkbox of checkboxes) checkbox.checked = (filters[key] ?? []).includes(checkbox.value);
    }
    this.match.value = filters.health_issue_match ?? "any";
    this.ageMin.value = filters.age_min ?? "";
    this.ageMax.value = filters.age_max ?? "";
    this.joinedFrom.value = filters.joined_from ?? "";
    this.joinedTo.value = filters.joined_to ?? "";
    this.changed();
  }

  changed() {
    const chosenUsers = [...this.users.values()];
    this.userSummary.textContent =
      chosenUsers.length === 0 ? "User: any" : chosenUsers.length === 1 ? `User: ${shorten(chosenUsers[0], 32)}` : `Users: ${chosenUsers.length} chosen`;
    this.userSummary.parentElement.classList.toggle("active", chosenUsers.length > 0);

    for (const [key, { checkboxes, summary, label }] of Object.entries(this.pickers)) {
      const chosen = checkboxes.filter((c) => c.checked).map((c) => c.value);
      summary.textContent = chosen.length === 0 ? `${label}: any` : `${label}: ${shorten(chosen.join(", "), 32)}`;
      summary.parentElement.classList.toggle("active", chosen.length > 0);
    }
    const filters = this.value;
    this.onChange(filters);

    // Count the matching users, but only after typing has paused for a moment.
    clearTimeout(this.countTimer);
    this.countTimer = setTimeout(async () => {
      this.count.textContent = "Counting…";
      try {
        const { users } = await postJson("users/count", filters);
        this.count.textContent = `${users.toLocaleString()} ${users === 1 ? "user matches" : "users match"}`;
        this.matching = users;
      } catch (error) {
        this.count.textContent = error.message;
      }
    }, 300);
  }
}

// An open list closes on a click anywhere outside it, or with the Escape key.
document.addEventListener("click", (event) => {
  for (const picker of document.querySelectorAll("details.picker[open]")) {
    if (!picker.contains(event.target)) picker.open = false;
  }
});
document.addEventListener("keydown", (event) => {
  if (event.key !== "Escape") return;
  for (const picker of document.querySelectorAll("details.picker[open]")) picker.open = false;
});

// The filters as one short line, e.g. "female · Age 25–35 · Pune, Maharashtra"
function describeFilters(filters) {
  const parts = [];
  if (filters.user_ids?.length) parts.push(`User: ${filters.user_ids.join(", ")}`);
  for (const [key, label] of CHOICE_FILTERS) {
    if (!filters[key]?.length) continue;
    const joiner = key === "health_issues" && filters.health_issue_match === "all" ? " and " : ", ";
    parts.push(`${label}: ${filters[key].join(joiner)}`);
  }
  if (filters.age_min != null || filters.age_max != null) parts.push(`Age ${filters.age_min ?? "any"}–${filters.age_max ?? "any"}`);
  if (filters.joined_from || filters.joined_to) parts.push(`Joined ${filters.joined_from ?? "…"} to ${filters.joined_to ?? "…"}`);
  return parts.length > 0 ? parts.join(" · ") : "All users";
}

// --- Small form helpers -------------------------------------------------------------

// A dropdown from [value, text] pairs
function select(choices) {
  const box = element("select");
  for (const [value, text] of choices) {
    const option = element("option", text);
    option.value = value;
    box.append(option);
  }
  return box;
}

function numberInput(placeholder) {
  const input = element("input", "", "small-input");
  input.type = "number";
  input.min = 0;
  input.max = 120;
  input.placeholder = placeholder;
  return input;
}

function dateInput() {
  const input = element("input", "", "small-input");
  input.type = "date";
  return input;
}

// A form field with its label above it
function field(text, control) {
  const box = element("label", "", "field");
  box.append(element("span", text), control);
  return box;
}

function labelled(text, control) {
  const label = element("label", text + " ", "labelled");
  label.append(control);
  return label;
}

function group(title, ...controls) {
  const box = element("div", "", "range");
  box.append(element("span", title));
  for (const control of controls) box.append(control);
  return box;
}
