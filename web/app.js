"use strict";

const PAGE_SIZE = 25;
const REVIEW_PAGE = 8;
const UNCATEGORIZED = "Uncategorized";

const euro = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR" });
const euroRound = new Intl.NumberFormat("de-DE", { style: "currency", currency: "EUR", maximumFractionDigits: 0 });
const plainNumber = new Intl.NumberFormat("de-DE", { minimumFractionDigits: 2, maximumFractionDigits: 2 });
const longDate = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "long", year: "numeric" });
const shortDate = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", year: "2-digit" });
const dayHeading = new Intl.DateTimeFormat("en-GB", { weekday: "short", day: "numeric", month: "long" });
const monthShort = new Intl.DateTimeFormat("en-GB", { month: "short" });
const monthOnly = new Intl.DateTimeFormat("en-GB", { month: "long" });
const monthLong = new Intl.DateTimeFormat("en-GB", { month: "long", year: "numeric" });

const $ = (id) => document.getElementById(id);

// The server sends money as exact strings; the browser only formats them.
const money = (text) => euro.format(Number(text));
const signedMoney = (text) => `${Number(text) > 0 ? "+" : ""}${money(text)}`;
const parseDate = (iso) => new Date(`${iso}T00:00:00`);
const monthDate = (month) => parseDate(`${month}-01`);
const keyId = (key) => JSON.stringify(key);
const sameMerchant = (a, b) => a.trim().toLowerCase() === b.trim().toLowerCase();

// Everything the page shows comes from here; listeners are attached once and read it.
const state = {
  datasets: [],
  dataset: "sample",
  report: null,
  changes: [],        // unsaved choices on a read-only dataset (the demo)
  cutoffDay: null,    // unsaved income cut-off day on a read-only dataset
  month: null,
  query: "",
  category: "",
  limit: PAGE_SIZE,
  reviewLimit: REVIEW_PAGE,
  picker: null,       // what the open picker is about
};

function el(tag, className, text) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (text !== undefined) node.textContent = text;
  return node;
}

function niceCeiling(value) {
  if (value <= 0) return 1;
  const magnitude = 10 ** Math.floor(Math.log10(value));
  const step = [1, 2, 2.5, 5, 10].find((s) => s * magnitude >= value);
  return step * magnitude;
}

function plural(count, word) {
  return `${count} ${word}${count === 1 ? "" : "s"}`;
}

/* ---------- Tooltip ---------- */

function setupTooltip(tooltip) {
  const show = (target, x, y) => {
    tooltip.innerHTML = "";
    tooltip.append(el("strong", "", target.dataset.tipTitle), document.createTextNode(target.dataset.tipText));
    tooltip.hidden = false;
    const box = tooltip.getBoundingClientRect();
    const left = Math.min(Math.max(8, x - box.width / 2), window.innerWidth - box.width - 8);
    const top = y - box.height - 12 < 8 ? y + 16 : y - box.height - 12;
    tooltip.style.left = `${left}px`;
    tooltip.style.top = `${top}px`;
  };
  const hide = () => { tooltip.hidden = true; };

  document.addEventListener("pointermove", (event) => {
    const target = event.target.closest("[data-tip-title]");
    if (target) show(target, event.clientX, event.clientY);
    else hide();
  });
  document.addEventListener("focusin", (event) => {
    const target = event.target.closest("[data-tip-title]");
    if (!target) return hide();
    const box = target.getBoundingClientRect();
    show(target, box.left + box.width / 2, box.top);
  });
  document.addEventListener("focusout", hide);
  window.addEventListener("scroll", hide, { passive: true });
}

/* ---------- Summary ---------- */

function renderSummary(report) {
  $("dataset-title").textContent = report.title;
  $("period").textContent = `${longDate.format(parseDate(report.first_date))} – ${longDate.format(parseDate(report.last_date))}`;

  const months = report.months.length;
  const unknown = Number(report.uncategorized_out);
  $("tile-count").textContent = report.count.toLocaleString("en-GB");
  $("tile-count-note").textContent = `Over ${plural(months, "month")} · ${signedMoney(report.left_over)} left over`;
  $("tile-coverage").textContent = `${Math.round(report.coverage * 100)} %`;
  $("tile-coverage-note").textContent = `${report.categorized} of ${report.count} · ${plural(report.rule_count, "rule")}`;
  $("tile-spending").textContent = euroRound.format(Number(report.spending));
  $("tile-spending-note").textContent = unknown > 0
    ? `+ ${euroRound.format(unknown)} not yet categorized`
    : `${euroRound.format(Number(report.spending) / months)} per month`;
  $("tile-income").textContent = euroRound.format(Number(report.income));
  $("tile-income-note").textContent = `${euroRound.format(Number(report.income) / months)} per month`;
}

function uncategorizedNote(node, amount) {
  node.hidden = !(Number(amount) > 0);
  node.innerHTML = "";
  if (node.hidden) return;
  const link = el("button", "link-button", "Categorize");
  link.type = "button";
  link.dataset.action = "go-review";
  node.append(`+ ${money(amount)} not yet categorized, not counted above.`, link);
}

/* ---------- Review: what still needs a category ---------- */

function renderReview(report) {
  const groups = report.review;
  const uncategorized = report.count - report.categorized;
  $("review-count").textContent = uncategorized > 0 ? `${plural(uncategorized, "transaction")} left` : "Done";
  $("demo-note").hidden = report.editable;
  $("review-done").hidden = groups.length > 0;

  const list = $("review-list");
  list.innerHTML = "";
  groups.slice(0, state.reviewLimit).forEach((group, index) => {
    const row = el("li", "review-row");
    const name = el("span", "review-name", group.name);
    name.append(el("span", "review-meta", `${plural(group.count, "payment")}`));
    const button = el("button", "button button-secondary", "Categorize");
    button.type = "button";
    button.dataset.action = "review";
    button.dataset.index = String(index);
    row.append(name, el("span", `review-amount${Number(group.amount) > 0 ? " amount-in" : ""}`, signedMoney(group.amount)), button);
    list.append(row);
  });

  const more = $("review-more");
  more.hidden = groups.length <= state.reviewLimit;
  more.textContent = `Show ${Math.min(REVIEW_PAGE, groups.length - state.reviewLimit)} more of ${groups.length} merchants`;
}

/* ---------- Monthly overview ---------- */

function averageSpending(report) {
  const values = report.months.map((m) => Number(m.spending));
  return values.reduce((a, b) => a + b, 0) / values.length;
}

function renderMonthOptions(report) {
  const select = $("month-select");
  select.innerHTML = "";
  for (const m of [...report.months].reverse()) select.append(new Option(monthLong.format(monthDate(m.month)), m.month));
}

function renderBars(container, rows, total) {
  container.innerHTML = "";
  const max = Math.max(...rows.map((r) => Number(r.amount)));
  for (const row of rows) {
    const value = Number(row.amount);
    const bar = el("div", "hbar");
    bar.tabIndex = 0;
    bar.dataset.tipTitle = row.category;
    bar.dataset.tipText = `${money(row.amount)} · ${Math.round((value / total) * 100)} % of spending`;
    bar.setAttribute("aria-label", `${row.category}: ${money(row.amount)}`);

    const track = el("div", "hbar-track");
    const fill = el("div", "hbar-fill");
    fill.style.width = `${(value / max) * 100}%`;
    track.append(fill);
    bar.append(el("span", "hbar-label", row.category), track, el("span", "hbar-value", euroRound.format(value)));
    container.append(bar);
  }
}

function categoryButton(transaction) {
  const classes = ["pill"];
  if (transaction.category === UNCATEGORIZED) classes.push("is-uncategorized");
  if (transaction.source === "you") classes.push("is-you");
  const button = el("button", classes.join(" "), transaction.category);
  button.type = "button";
  button.dataset.action = "pick";
  button.dataset.key = keyId(transaction.key);
  button.title = transaction.source === "you" ? "Set by you. Click to change." : "Click to change";
  return button;
}

function renderDayList(container, transactions) {
  container.innerHTML = "";
  const byDay = new Map();
  for (const t of transactions) {
    if (!byDay.has(t.date)) byDay.set(t.date, []);
    byDay.get(t.date).push(t);
  }
  for (const [day, items] of byDay) {
    const group = el("div", "day-group");
    const dayTotal = items.reduce((sum, t) => sum + Number(t.amount), 0);
    const head = el("div", "day-head");
    head.append(el("span", "", dayHeading.format(parseDate(day))), el("span", "", euro.format(dayTotal)));
    group.append(head);
    for (const t of items) {
      const item = el("div", "day-item");
      const amount = el("span", `day-amount${Number(t.amount) > 0 ? " amount-in" : ""}`, signedMoney(t.amount));
      const name = el("span", "day-name", t.name);
      name.title = t.description;
      item.append(name, amount, categoryButton(t));
      group.append(item);
    }
    container.append(group);
  }
}

function renderMonthOverview() {
  const report = state.report;
  const index = report.months.findIndex((m) => m.month === state.month);
  const month = report.months[index];
  const name = monthOnly.format(monthDate(month.month));

  $("month-select").value = month.month;
  $("month-prev").disabled = index === 0;
  $("month-next").disabled = index === report.months.length - 1;

  $("month-spending-label").textContent = `Spent in ${name}`;
  $("month-spending").textContent = money(month.spending);
  const average = averageSpending(report);
  const change = average > 0 ? (Number(month.spending) - average) / average : 0;
  $("month-compare").textContent = Math.abs(change) < 0.05
    ? `About average (${euroRound.format(average)} per month)`
    : `${Math.round(Math.abs(change) * 100)} % ${change > 0 ? "above" : "below"} your average of ${euroRound.format(average)}`;
  $("month-income").textContent = money(month.income);
  renderIncomeHint(month);
  $("month-left-over").textContent = signedMoney(month.left_over);
  $("month-count").textContent = String(month.count);

  const rows = month.spending_by_category;
  $("month-categories-empty").hidden = rows.length > 0;
  renderBars($("month-categories"), rows, Number(month.spending));
  uncategorizedNote($("month-uncategorized"), month.uncategorized_out);

  renderDayList($("month-transactions"), report.transactions.filter((t) => t.date.startsWith(month.month)));

  for (const column of document.querySelectorAll(".column")) {
    column.classList.toggle("is-selected", column.dataset.month === month.month);
  }
}

function renderIncomeHint(month) {
  const parts = [];
  const previous = new Date(monthDate(month.month));
  previous.setMonth(previous.getMonth() - 1);
  const next = new Date(monthDate(month.month));
  next.setMonth(next.getMonth() + 1);
  if (Number(month.income_arrived_early) !== 0) {
    parts.push(`Incl. ${money(month.income_arrived_early)} that arrived in ${monthOnly.format(previous)}`);
  }
  if (Number(month.income_moved_on) !== 0) {
    parts.push(`${money(month.income_moved_on)} that arrived now counts for ${monthOnly.format(next)}`);
  }
  $("month-income-hint").textContent = parts.join(" · ");
  $("month-income-hint").hidden = parts.length === 0;
}

const ordinal = (day) => `${day}${day % 10 === 1 && day !== 11 ? "st" : day % 10 === 2 && day !== 12 ? "nd" : day % 10 === 3 && day !== 13 ? "rd" : "th"}`;

function renderCutoff(report) {
  const select = $("cutoff-day");
  select.innerHTML = "";
  select.append(new Option("counts in the month it arrives", ""));
  for (let day = 10; day <= 31; day += 1) {
    select.append(new Option(`on the ${ordinal(day)} or later counts for the next month`, String(day)));
  }
  const day = report.income_cutoff_day;
  if (day !== null && day < 10) select.append(new Option(`on the ${ordinal(day)} or later counts for the next month`, String(day)));
  select.value = day === null ? "" : String(day);
  $("cutoff-status").textContent = "";
}

async function changeCutoff(value) {
  const day = value === "" ? null : Number(value);
  const status = $("cutoff-status");
  try {
    if (state.report.editable) {
      await postJson(`/api/${state.dataset}/settings`, { income_cutoff_day: day });
      await refresh();
      $("cutoff-status").textContent = "Saved";
    } else {
      state.cutoffDay = day;
      await refresh();
      $("cutoff-status").textContent = "Not saved in the demo";
    }
  } catch (error) {
    status.textContent = `Couldn't change it: ${error.message}`;
  }
}

function selectMonth(month) {
  state.month = month;
  renderMonthOverview();
}

function stepMonth(offset) {
  const months = state.report.months;
  const index = months.findIndex((m) => m.month === state.month) + offset;
  if (index >= 0 && index < months.length) selectMonth(months[index].month);
}

/* ---------- Balance check ---------- */

function renderBalanceResult(result) {
  const box = $("balance-result");
  const ok = result.matches;
  box.className = `balance-result ${ok ? "is-good" : "is-bad"}`;
  box.innerHTML = ok
    ? `<svg class="icon status-icon" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8"/><path d="m6.5 10.2 2.3 2.3 4.7-4.8"/></svg>`
    : `<svg class="icon status-icon" viewBox="0 0 20 20" aria-hidden="true"><circle cx="10" cy="10" r="8"/><path d="M10 6v5m0 3h.01"/></svg>`;
  const text = el("span");
  if (ok) {
    text.innerHTML = "<strong>Balance matches.</strong> ";
    text.append("Every transaction adds up to exactly the balance in the app.");
  } else {
    const diff = Number(result.difference);
    text.innerHTML = `<strong>Off by ${euro.format(Math.abs(diff))}.</strong> `;
    text.append(diff > 0
      ? "The export adds up to more than the bank shows. Something is counted twice or doesn't belong."
      : "The export adds up to less than the bank shows. A transaction is missing; was the full history exported?");
  }
  box.append(text);
}

function showBalanceMessage(message) {
  const box = $("balance-result");
  box.className = "balance-result is-bad";
  box.textContent = message;
}

async function checkBalance() {
  const typed = $("balance-input").value.trim();
  if (!typed) return showBalanceMessage("Type the balance your banking app shows, like 1.234,56");
  try {
    renderBalanceResult(await postJson(`/api/${state.dataset}/balance-check`, { balance: typed }));
  } catch (error) {
    showBalanceMessage(error.message);
  }
}

function renderBalance(report, firstLoad) {
  $("balance-count").textContent = report.count.toLocaleString("en-GB");
  if (!firstLoad) return;
  $("balance-result").textContent = "";
  const input = $("balance-input");
  if (report.app_balance !== null) {
    input.value = plainNumber.format(Number(report.app_balance));
    input.placeholder = "";
    $("balance-hint").textContent = "The field holds the sample account's real balance. Change it and watch the check catch the gap.";
    checkBalance();
  } else {
    input.value = "";
    input.placeholder = "e.g. 1.234,56";
    $("balance-hint").textContent = "Type the balance your banking app shows right now.";
  }
}

/* ---------- Charts ---------- */

function renderCategoryChart(report) {
  renderBars($("category-chart"), report.spending_by_category, Number(report.spending));
  uncategorizedNote($("total-uncategorized"), report.uncategorized_out);
}

function renderMonthChart(report) {
  const chart = $("month-chart");
  chart.innerHTML = "";
  const rows = report.months;
  const top = niceCeiling(Math.max(...rows.map((r) => Number(r.spending))));
  $("month-average").textContent = `Average ${euroRound.format(averageSpending(report))} per month`;

  const grid = el("div", "columns-grid");
  for (const fraction of [0, 0.5, 1]) {
    const line = el("div", `grid-line${fraction === 0 ? " is-base" : ""}`);
    line.style.top = `${(1 - fraction) * 100}%`;
    line.append(el("span", "grid-label", euroRound.format(top * fraction)));
    grid.append(line);
  }

  const columns = el("div", "columns");
  rows.forEach((row, index) => {
    const date = monthDate(row.month);
    const unknown = Number(row.uncategorized_out);
    const column = el("button", "column");
    column.type = "button";
    column.dataset.month = row.month;
    column.dataset.tipTitle = monthLong.format(date);
    column.dataset.tipText = `${money(row.spending)} spent${unknown > 0 ? ` · + ${money(row.uncategorized_out)} uncategorized` : ""}`;
    column.setAttribute("aria-label", `${monthLong.format(date)}: ${money(row.spending)} spent. Open in overview.`);

    const plot = el("div", "column-plot");
    const fill = el("div", "column-fill");
    fill.style.height = `${Math.max(0, Number(row.spending) / top) * 100}%`;
    plot.append(fill);

    const label = el("div", "column-label", monthShort.format(date));
    if (index === 0 || date.getMonth() === 0) label.append(el("b", "", String(date.getFullYear())));
    column.append(plot, label);
    columns.append(column);
  });

  chart.append(grid, columns);
}

/* ---------- Table ---------- */

function renderCategoryOptions(report) {
  const counts = new Map();
  for (const t of report.transactions) counts.set(t.category, (counts.get(t.category) || 0) + 1);
  const select = $("category-filter");
  select.innerHTML = "";
  select.append(new Option(`All categories (${report.count})`, ""));
  for (const category of [...report.categories, UNCATEGORIZED]) {
    if (counts.has(category)) select.append(new Option(`${category} (${counts.get(category)})`, category));
  }
  select.value = counts.has(state.category) ? state.category : "";
  state.category = select.value;
}

function matchesFilters(transaction) {
  if (state.category && transaction.category !== state.category) return false;
  if (!state.query) return true;
  return `${transaction.name} ${transaction.description}`.toLowerCase().includes(state.query);
}

function tableRow(t) {
  const row = el("tr");
  const name = el("td", "cell-name", t.name);
  if (t.description && t.description !== t.name) name.append(el("span", "cell-desc", t.description));
  const category = el("td");
  category.append(categoryButton(t));
  const amount = el("td", `num${Number(t.amount) > 0 ? " amount-in" : ""}`, signedMoney(t.amount));
  row.append(el("td", "cell-date", shortDate.format(parseDate(t.date))), name, category, amount);
  return row;
}

function renderTable() {
  const matching = state.report.transactions.filter(matchesFilters);
  const shown = Math.min(state.limit, matching.length);
  const body = $("table-body");
  body.innerHTML = "";
  body.append(...matching.slice(0, shown).map(tableRow));

  $("table-count").textContent = `Showing ${shown} of ${matching.length}`;
  $("table-empty").hidden = matching.length > 0;
  const more = $("show-more");
  more.hidden = matching.length <= state.limit;
  more.textContent = `Show ${Math.min(PAGE_SIZE, matching.length - shown)} more`;
}

/* ---------- Category picker ---------- */

function chip(category, checked) {
  const label = el("label", "chip");
  const input = document.createElement("input");
  input.type = "radio";
  input.name = "category";
  input.value = category;
  input.checked = checked;
  label.append(input, el("span", "", category));
  return label;
}

function updateRememberHint() {
  const picker = state.picker;
  const remember = $("picker-remember").checked;
  const checked = document.querySelector('#picker-form input[name="category"]:checked');
  const target = checked ? checked.value : "the chosen category";
  $("picker-remember-hint").textContent = remember
    ? `Adds a rule: all ${plural(picker.merchantCount, "payment")} from this merchant, and future ones, become ${target}.`
    : `Only ${picker.keys.length === 1 ? "this transaction changes" : `these ${picker.keys.length} transactions change`}. Good for one-offs.`;
}

function openPicker({ title, transactions, rememberDefault }) {
  const report = state.report;
  const current = transactions[0].category;
  const merchantCount = report.transactions.filter((t) => sameMerchant(t.name, transactions[0].name)).length;
  state.picker = { title, keys: transactions.map((t) => t.key), pattern: transactions[0].name, merchantCount };

  const total = transactions.reduce((sum, t) => sum + Number(t.amount), 0);
  $("picker-title").textContent = title;
  $("picker-meta").textContent = `${plural(transactions.length, "transaction")} · ${euro.format(total)}` +
    (current !== UNCATEGORIZED && transactions.length === 1 ? ` · now ${current}` : "");

  const list = $("picker-transactions");
  list.innerHTML = "";
  for (const t of transactions.slice(0, 6)) {
    const item = el("li");
    item.append(el("span", "", `${shortDate.format(parseDate(t.date))} · ${t.description || t.name}`), el("span", "", signedMoney(t.amount)));
    list.append(item);
  }
  if (transactions.length > 6) list.append(el("li", "", `+ ${transactions.length - 6} more`));

  const spending = $("picker-spending");
  const other = $("picker-other");
  spending.innerHTML = "";
  other.innerHTML = "";
  for (const category of report.categories) {
    const target = report.groups[category] === "Spending" ? spending : other;
    target.append(chip(category, category === current));
  }

  $("picker-remember").checked = rememberDefault;
  $("picker-save").disabled = current === UNCATEGORIZED;
  $("picker-error").hidden = true;
  updateRememberHint();
  $("picker").showModal();
}

function openPickerForGroup(index) {
  const group = state.report.review[index];
  const ids = new Set(group.keys.map(keyId));
  const transactions = state.report.transactions.filter((t) => ids.has(keyId(t.key)));
  openPicker({ title: group.name, transactions, rememberDefault: true });
}

function openPickerForTransaction(id) {
  const transaction = state.report.transactions.find((t) => keyId(t.key) === id);
  // Fixing one transaction a rule got wrong should not silently change all the others.
  openPicker({ title: transaction.name, transactions: [transaction], rememberDefault: transaction.source === "none" });
}

async function savePicker() {
  const checked = document.querySelector('#picker-form input[name="category"]:checked');
  if (!checked) return;
  const change = {
    category: checked.value,
    keys: state.picker.keys,
    remember: $("picker-remember").checked,
    pattern: state.picker.pattern,
  };
  $("picker-save").disabled = true;
  try {
    if (state.report.editable) await postJson(`/api/${state.dataset}/categorize`, change);
    else state.changes.push(change);
    await refresh();
    $("picker").close();
  } catch (error) {
    if (!state.report.editable) state.changes.pop();
    $("picker-error").textContent = error.message;
    $("picker-error").hidden = false;
    $("picker-save").disabled = false;
  }
}

/* ---------- Data ---------- */

async function postJson(url, body) {
  const response = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(data.detail || `Server answered ${response.status}`);
  return data;
}

async function fetchReport(datasetId) {
  const same = datasetId === state.dataset;
  return postJson(`/api/${datasetId}/report`, {
    changes: same ? state.changes : [],
    income_cutoff_day: same ? state.cutoffDay : null,
  });
}

function renderAll(firstLoad) {
  const report = state.report;
  if (!report.months.some((m) => m.month === state.month)) state.month = report.months[report.months.length - 1].month;
  renderDatasetSwitch();
  renderSummary(report);
  renderReview(report);
  renderMonthOptions(report);
  renderCutoff(report);
  renderMonthChart(report);
  renderMonthOverview();
  renderBalance(report, firstLoad);
  renderCategoryChart(report);
  renderCategoryOptions(report);
  renderTable();
}

async function refresh() {
  state.report = await fetchReport(state.dataset);
  renderAll(false);
}

async function showDataset(datasetId) {
  if (datasetId !== state.dataset) {
    state.changes = [];
    state.cutoffDay = null;
  }
  const report = await fetchReport(datasetId);
  state.dataset = datasetId;
  state.report = report;
  state.month = null;
  state.query = "";
  state.category = "";
  state.limit = PAGE_SIZE;
  state.reviewLimit = REVIEW_PAGE;
  $("search").value = "";
  renderAll(true);
}

function renderDatasetSwitch() {
  const container = $("dataset-switch");
  container.hidden = state.datasets.length < 2;
  container.innerHTML = "";
  for (const dataset of state.datasets) {
    const button = el("button", "", dataset.id === "sample" ? "Sample data" : "My data");
    button.type = "button";
    button.dataset.dataset = dataset.id;
    button.setAttribute("aria-pressed", String(dataset.id === state.dataset));
    container.append(button);
  }
}

async function downloadExcel() {
  const response = await fetch(`/api/${state.dataset}/excel`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ changes: state.changes }),
  });
  if (!response.ok) throw new Error(`Server answered ${response.status}`);
  const url = URL.createObjectURL(await response.blob());
  const link = el("a");
  link.href = url;
  link.download = `${state.dataset}-expenses.xlsx`;
  document.body.append(link);
  link.click();
  link.remove();
  URL.revokeObjectURL(url);
}

/* ---------- Wiring (once) ---------- */

function setupControls() {
  $("month-select").addEventListener("change", (event) => selectMonth(event.target.value));
  $("month-prev").addEventListener("click", () => stepMonth(-1));
  $("month-next").addEventListener("click", () => stepMonth(1));
  $("cutoff-day").addEventListener("change", (event) => changeCutoff(event.target.value));
  $("month-chart").addEventListener("click", (event) => {
    const column = event.target.closest(".column");
    if (!column) return;
    selectMonth(column.dataset.month);
    $("month-overview").scrollIntoView();
  });

  // One listener for every "Categorize", category pill and "go to review" button.
  $("results").addEventListener("click", (event) => {
    const target = event.target.closest("[data-action]");
    if (!target) return;
    if (target.dataset.action === "review") openPickerForGroup(Number(target.dataset.index));
    if (target.dataset.action === "pick") openPickerForTransaction(target.dataset.key);
    if (target.dataset.action === "go-review") $("review").scrollIntoView();
  });
  $("review-more").addEventListener("click", () => {
    state.reviewLimit += REVIEW_PAGE;
    renderReview(state.report);
  });

  $("picker-form").addEventListener("change", () => {
    $("picker-save").disabled = !document.querySelector('#picker-form input[name="category"]:checked');
    updateRememberHint();
  });
  $("picker-form").addEventListener("submit", (event) => {
    event.preventDefault();
    savePicker();
  });
  $("picker-cancel").addEventListener("click", () => $("picker").close());
  $("picker-close").addEventListener("click", () => $("picker").close());

  $("balance-form").addEventListener("submit", (event) => {
    event.preventDefault();
    checkBalance();
  });

  $("search").addEventListener("input", (event) => {
    state.query = event.target.value.trim().toLowerCase();
    state.limit = PAGE_SIZE;
    renderTable();
  });
  $("category-filter").addEventListener("change", (event) => {
    state.category = event.target.value;
    state.limit = PAGE_SIZE;
    renderTable();
  });
  $("show-more").addEventListener("click", () => {
    state.limit += PAGE_SIZE;
    renderTable();
  });

  $("excel-button").addEventListener("click", () => downloadExcel().catch(showLoadError));

  $("dataset-switch").addEventListener("click", async (event) => {
    const button = event.target.closest("button[data-dataset]");
    if (!button || button.dataset.dataset === state.dataset) return;
    try {
      await showDataset(button.dataset.dataset);
    } catch (error) {
      showLoadError(error);
    }
  });
}

function showLoadError(error) {
  $("load-error").textContent = `Something went wrong: ${error.message}`;
  $("load-error").hidden = false;
}

function setupRun() {
  const button = $("run");
  const results = $("results");

  const run = async (event) => {
    event.preventDefault();
    if (state.report) {
      results.scrollIntoView();
      return;
    }
    button.setAttribute("aria-busy", "true");
    $("load-error").hidden = true;
    try {
      state.datasets = await (await fetch("/api/datasets")).json();
      await showDataset("sample");
      results.hidden = false;
      button.querySelector(".button-label").textContent = "View the results";
      results.scrollIntoView();
    } catch (error) {
      showLoadError(error);
    } finally {
      button.removeAttribute("aria-busy");
    }
  };

  for (const trigger of document.querySelectorAll("[data-run]")) trigger.addEventListener("click", run);
}

setupTooltip($("tooltip"));
setupControls();
setupRun();
