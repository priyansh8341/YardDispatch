"use strict";

const byId = (id) => document.getElementById(id);
const editor = byId("editor");
const form = byId("order-form");
const scenarios = document.querySelectorAll("[data-scene]");
const priorities = { standard: "Standard", high: "High", urgent: "Urgent" };
const fieldNames = { site: "site", pallets: "pallet count", earliest: "earliest arrival",
  latest: "latest arrival", travelMinutes: "one-way drive", priority: "priority" };
let demo;
let orders = [];
let active = [true, true];
let current;
let revision = 0;
let editing = null;

function element(tag, className, value) {
  const node = document.createElement(tag);
  if (className) node.className = className;
  if (value !== undefined) node.textContent = value;
  return node;
}

async function api(path, payload) {
  const response = await fetch(path, payload === undefined ? {} : {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload),
  });
  const result = await response.json();
  if (!response.ok) throw new Error(result.error || "The request did not complete.");
  return result;
}

function notice(message, error = false) {
  byId("notice").textContent = message;
  byId("notice").classList.toggle("error", error);
}

function fleet() {
  const controls = demo.trucks.map((truck, index) => {
    const label = element("label");
    const input = element("input");
    input.type = "checkbox";
    input.checked = active[index];
    input.addEventListener("change", () => {
      active[index] = input.checked;
      customScenario();
      updatePlan();
    });
    label.append(input, document.createTextNode(`${truck.name} · ${truck.capacity} pallets`));
    return label;
  });
  byId("fleet").replaceChildren(...controls);
}

function renderMetrics(result) {
  const { scheduled, exceptions } = result;
  const metrics = [
    ["Scheduled orders", `${scheduled.length} / ${orders.length}`],
    ["Needs attention", exceptions.length, exceptions.length > 0],
    ["Pallets scheduled", scheduled.reduce((sum, order) => sum + order.pallets, 0)],
    ["Moved from standard day", scheduled.filter((order) => order.change === "Moved").length],
  ];
  byId("metrics").replaceChildren(...metrics.map(([label, value, warning]) => {
    const card = element("div", `metric${warning ? " warn" : ""}`);
    const list = element("dl");
    list.style.margin = "0";
    list.append(element("dt", "", label), element("dd", "", value));
    card.append(list);
    return card;
  }));
}

function renderLanes(scheduled) {
  const axisRow = element("div", "axis-row");
  const axis = element("div", "axis");
  for (let hour = 7; hour <= 17; hour += 1) {
    axis.append(element("span", "", `${String(hour).padStart(2, "0")}:00`));
  }
  axisRow.append(element("span"), axis);
  const lanes = demo.trucks.map((truck, index) => {
    const lane = element("div", "lane");
    const label = element("div", "lane-label");
    label.append(element("strong", "", truck.name), element("small", "", `${truck.capacity} pallets`));
    const track = element("div", active[index] ? "track" : "track offline");
    if (!active[index]) track.textContent = "Unavailable for this shift";
    for (const trip of scheduled.filter((order) => order.truck === index)) {
      const block = element("div", `trip ${trip.change.toLowerCase()}`);
      block.style.left = `calc(${trip.loadSlot * 5}% + 2px)`;
      block.style.width = `calc(${(trip.returnSlot - trip.loadSlot) * 5}% - 4px)`;
      block.title = `${trip.site} · Load ${trip.load} · Arrive ${trip.arrival} · Return ${trip.return} · ${trip.change}`;
      block.append(element("strong", "", trip.code), element("span", "", `Site ${trip.arrival}`));
      track.append(block);
    }
    lane.append(label, track);
    return lane;
  });
  byId("lanes").replaceChildren(axisRow, ...lanes);
}

function renderExceptions(exceptions) {
  if (exceptions.length === 0) {
    byId("exceptions").replaceChildren(element("div", "empty", "All current orders fit the shift."));
    return;
  }
  byId("exceptions").replaceChildren(...exceptions.map((order) => {
    const card = element("article", "exception-card");
    card.append(element("strong", "", `${order.code} · ${order.site}`),
      element("p", "", order.reason),
      element("p", "", `${priorities[order.priority]} · ${order.pallets} pallets${order.wasPlanned ? " · Previously scheduled" : ""}`));
    return card;
  }));
}

function renderOrders(scheduled) {
  const assignments = new Map(scheduled.map((order) => [order.code, order]));
  const rows = orders.map((order, index) => {
    const entry = assignments.get(order.code);
    const tr = element("tr");
    const site = element("td");
    site.append(element("strong", "", order.site), element("small", "", `${order.code} · ${priorities[order.priority]}`));
    const status = element("td");
    status.append(element("span", `order-status${entry ? "" : " exception"}`, entry ?
      `${demo.trucks[entry.truck].name} · ${entry.arrival}` : "Unscheduled"));
    const action = element("td");
    const button = element("button", "button secondary", "Edit");
    button.type = "button";
    button.setAttribute("aria-label", `Edit ${order.code}`);
    button.addEventListener("click", () => openEditor(order, index));
    action.append(button);
    tr.append(site, element("td", "", order.pallets), element("td", "", `${order.earliest}–${order.latest}`), status, action);
    return tr;
  });
  byId("orders").replaceChildren(...rows);
}

function showPlan(result) {
  current = result;
  renderMetrics(result);
  renderLanes(result.scheduled);
  renderExceptions(result.exceptions);
  renderOrders(result.scheduled);
  byId("export").disabled = result.scheduled.length === 0;
  notice("");
}

async function updatePlan() {
  const request = ++revision;
  notice("Updating the schedule…");
  byId("export").disabled = true;
  try {
    const result = await api("/api/plan", { orders, active });
    if (revision === request) showPlan(result);
  } catch (error) {
    if (revision === request) notice(error.message, true);
  }
}

function customScenario() {
  for (const button of scenarios) button.setAttribute("aria-pressed", "false");
}

function scene(name) {
  orders = demo.orders.map((order) => ({ ...order }));
  if (name === "urgent") orders.push({ ...demo.urgentOrder });
  active = [name !== "breakdown", true];
  for (const button of scenarios) button.setAttribute("aria-pressed", String(button.dataset.scene === name));
  fleet();
  return updatePlan();
}

function nextCode() {
  let index = 107;
  while (orders.some((order) => order.code.toUpperCase() === `YD-${index}`)) index += 1;
  return `YD-${index}`;
}

function openEditor(data, index = null, missing = []) {
  editing = index;
  form.reset();
  byId("editor-error").textContent = "";
  byId("draft-note").textContent = missing.length
    ? `Check the suggested details and supply these fields: ${missing.map((field) => fieldNames[field]).join(", ")}.`
    : data.code ? "" : "Review the suggested details against the original message before saving.";
  byId("editor-title").textContent = index === null ? "Add delivery order" : `Edit ${data.code}`;
  byId("remove-order").hidden = index === null;
  const values = { code: nextCode(), ...data };
  for (const [key, value] of Object.entries(values)) {
    form.elements.namedItem(key).value = value;
  }
  editor.showModal();
}

async function changeOrders(next) {
  const request = ++revision;
  const submit = form.querySelector('button[type="submit"]');
  submit.disabled = true;
  byId("remove-order").disabled = true;
  byId("editor-error").textContent = "";
  try {
    const result = await api("/api/plan", { orders: next, active });
    if (revision !== request || !editor.open) return;
    orders = next;
    customScenario();
    showPlan(result);
    editor.close();
  } catch (error) {
    if (revision === request && editor.open) byId("editor-error").textContent = error.message;
  } finally {
    submit.disabled = false;
    byId("remove-order").disabled = false;
  }
}

function csvCell(value) {
  const text = String(value);
  const safe = /^[=+@\-\t\r\n]/.test(text.trimStart()) ? "'" + text : text;
  return '"' + safe.replaceAll('"', '""') + '"';
}

byId("export").addEventListener("click", () => {
  const rows = [["Order", "Site", "Pallets", "Truck", "Load", "Arrive", "Return", "Change"],
    ...current.scheduled.map((row) => [row.code, row.site, row.pallets, demo.trucks[row.truck].name,
      row.load, row.arrival, row.return, row.change])];
  const url = URL.createObjectURL(new Blob([rows.map((row) => row.map(csvCell).join(",")).join("\r\n")],
    { type: "text/csv;charset=utf-8" }));
  const link = element("a");
  link.href = url;
  link.download = "yard-dispatch-plan.csv";
  link.click();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
});

byId("new-order").addEventListener("click", () => {
  if (!demo) return;
  if (orders.length === 8) {
    notice("This demo supports eight orders. Remove one before adding another.", true);
    return;
  }
  openEditor({ code: nextCode(), priority: "standard" });
});
byId("cancel-order").addEventListener("click", () => editor.close());
byId("remove-order").addEventListener("click", () => changeOrders(orders.filter((_, index) => index !== editing)));
form.addEventListener("submit", (event) => {
  event.preventDefault();
  const record = Object.fromEntries(new FormData(form));
  record.pallets = Number(record.pallets);
  record.travelMinutes = Number(record.travelMinutes);
  const next = [...orders];
  if (editing === null) next.push(record);
  else next[editing] = record;
  changeOrders(next);
});

for (const button of scenarios) button.addEventListener("click", () => {
  if (demo) scene(button.dataset.scene);
});
byId("example").addEventListener("click", () => {
  if (demo) byId("message").value = demo.example;
});
byId("draft").addEventListener("click", async () => {
  if (!demo) return;
  const button = byId("draft");
  const status = byId("ai-status");
  if (orders.length === 8) {
    status.textContent = "Remove one of the eight orders before adding a draft.";
    return;
  }
  const source = byId("message").value;
  button.disabled = true;
  status.textContent = "Waiting for the local model…";
  try {
    const draft = await api("/api/suggest", { text: source });
    if (byId("message").value !== source) {
      status.textContent = "The message changed. Extract details again to use the updated text.";
      return;
    }
    if (editor.open || orders.length >= 8) {
      status.textContent = "Close the order editor or free an order slot, then extract again.";
      return;
    }
    status.textContent = "Draft ready for review.";
    openEditor(draft.fields, null, draft.missing);
  } catch (error) {
    status.textContent = error.message;
  } finally {
    button.disabled = false;
  }
});

async function start() {
  try {
    demo = await api("/api/demo");
    await scene("standard");
  } catch (error) {
    notice(error.message, true);
  }
}

start();
