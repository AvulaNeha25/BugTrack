"use strict";

const byId = (id) => document.getElementById(id);
const tokenKey = "bugtrack.access_token";
const priorities = ["LOW", "MEDIUM", "HIGH", "CRITICAL"];
const transitions = {
  OPEN: ["IN_PROGRESS"],
  IN_PROGRESS: ["OPEN", "RESOLVED"],
  RESOLVED: ["CLOSED", "OPEN"],
  CLOSED: ["OPEN"],
};
const historyLabels = {
  CREATED: "Bug created",
  STATUS_CHANGED: "Status changed",
  PRIORITY_CHANGED: "Priority changed",
  ASSIGNED: "Assignment changed",
};
const views = document.querySelectorAll(".view");
const dateFormat = new Intl.DateTimeFormat(undefined, { dateStyle: "medium", timeStyle: "short" });

let token = localStorage.getItem(tokenKey);
let user = null;
let view = "auth";
let activeBugId = null;
let page = 1;
let viewVersion = 0;
let listRequest = 0;
let filters = new URLSearchParams();

function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function label(value) {
  return value.toLowerCase().split("_").map((word) => word[0].toUpperCase() + word.slice(1)).join(" ");
}

function option(value) {
  return new Option(label(value), value);
}

function pill(value) {
  return element("span", label(value), "pill " + value.toLowerCase().replaceAll("_", "-"));
}

function message(text = "", isError = false) {
  const banner = byId("message");
  banner.textContent = text;
  banner.classList.toggle("error", isError);
  banner.hidden = !text;
}

function errorText(detail, status) {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail.map(({ loc = [], msg }) => {
      const field = loc.slice(1).join(" › ").replaceAll("_", " ");
      return field ? field + ": " + msg : msg;
    }).join(" ");
  }
  return "Request failed (" + status + ").";
}

async function api(path, { method = "GET", body, authenticated = true } = {}) {
  const requestToken = authenticated ? token : null;
  const headers = {};
  if (requestToken) headers.Authorization = "Bearer " + requestToken;
  if (body !== undefined) headers["Content-Type"] = "application/json";

  let response;
  try {
    response = await fetch(path, { method, headers, body: JSON.stringify(body) });
  } catch {
    throw new Error("Could not reach BugTrack. Check that the server is running.");
  }
  const data = await response.json().catch(() => null);
  if (!response.ok) {
    if (response.status === 401 && requestToken && requestToken === token) {
      endSession();
    }
    throw new Error(errorText(data?.detail, response.status));
  }
  return data;
}

function showAuth(register = false) {
  byId("auth-title").textContent = register ? "Create an account" : "Sign in";
  byId("register-form").hidden = !register;
  byId("login-form").hidden = register;
}

function showView(name) {
  view = name;
  viewVersion += 1;
  byId("auth").hidden = name !== "auth";
  byId("navigation").hidden = byId("account").hidden = name === "auth";
  for (const section of views) section.hidden = section.id !== name;
  for (const button of byId("navigation").querySelectorAll("button")) {
    const current = name === "dashboard" ? "dashboard" : "bugs";
    if (button.dataset.view === current) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  if (name !== "auth") byId(name + "-title").focus();
  return viewVersion;
}

function endSession() {
  localStorage.removeItem(tokenKey);
  token = user = activeBugId = null;
  page = 1;
  filters = new URLSearchParams();
  byId("filters").reset();
  byId("create-form").reset();
  byId("comment-form").reset();
  showAuth();
  showView("auth");
}

async function startSession() {
  user = await api("/auth/me");
  byId("account-name").textContent = user.name;
  navigate("bugs");
}

function onSubmit(id, handler) {
  const form = byId(id);
  form.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submit = form.querySelector('button[type="submit"]');
    if (submit.disabled) return;
    submit.disabled = true;
    message();
    try {
      await handler(Object.fromEntries(new FormData(form)), form);
    } catch (error) {
      message(error.message, true);
    } finally {
      submit.disabled = false;
    }
  });
}

function navigate(name) {
  if (!user) return;
  message();
  showView(name);
  if (name === "bugs") loadBugs(page);
  if (name === "dashboard") loadDashboard();
}

async function loadBugs(requestedPage) {
  const request = ++listRequest;
  const version = viewVersion;
  byId("bug-table").hidden = byId("pager").hidden = true;
  const state = byId("bug-list-state");
  state.textContent = "Loading bugs…";
  state.hidden = false;
  const query = new URLSearchParams(filters);
  query.set("page", requestedPage);
  try {
    const result = await api("/bugs?" + query);
    if (version !== viewVersion || request !== listRequest) return;
    page = result.page;
    const lastPage = Math.max(1, Math.ceil(result.total / result.page_size));
    if (page > lastPage) {
      loadBugs(lastPage);
      return;
    }
    const rows = result.items.map((bug) => {
      const title = element("button", bug.title, "text-button bug-link");
      title.type = "button";
      title.addEventListener("click", () => openBug(bug.id));
      const row = document.createElement("tr");
      row.insertCell().append(title, element("span", "#" + bug.id, "bug-number"));
      row.insertCell().append(pill(bug.status));
      row.insertCell().append(pill(bug.priority));
      return row;
    });
    byId("bug-rows").replaceChildren(...rows);
    byId("bug-table").hidden = rows.length === 0;
    state.hidden = rows.length > 0;
    state.textContent = "No bugs match these filters.";
    const countLabel = result.total === 1 ? "1 bug" : result.total + " bugs";
    byId("page-label").textContent = countLabel + " · Page " + page + " of " + lastPage;
    byId("previous-page").disabled = page === 1;
    byId("next-page").disabled = page >= lastPage;
    byId("pager").hidden = result.total === 0;
  } catch (error) {
    if (version === viewVersion && request === listRequest) state.textContent = error.message;
    else if (!user && view === "auth") message(error.message, true);
  }
}

function renderBug(bug) {
  byId("detail-title").textContent = bug.title;
  byId("bug-description").textContent = bug.description;
  byId("bug-metadata").replaceChildren(
    element("span", "#" + bug.id),
    pill(bug.status),
    pill(bug.priority),
    element("span", "Reported by user #" + bug.reported_by),
    element("span", bug.assigned_to ? "Assigned to user #" + bug.assigned_to : "Unassigned"),
  );
  const canChange = user.role === "admin" || user.id === bug.reported_by || user.id === bug.assigned_to;
  byId("status-form").hidden = !canChange;
  byId("new-status").replaceChildren(...transitions[bug.status].map(option));
}

function renderEntries(id, entries, emptyText, describe) {
  const rows = entries.map((entry) => {
    const item = document.createElement("li");
    const actor = entry.user_id ?? entry.changed_by;
    item.append(
      element("p", describe(entry)),
      element("small", "User #" + actor + " · " + dateFormat.format(new Date(entry.created_at))),
    );
    return item;
  });
  byId(id).replaceChildren(...(rows.length ? rows : [element("li", emptyText)]));
}

async function refreshDetail(id, version) {
  const path = "/bugs/" + id;
  const [bug, comments, history] = await Promise.all([
    api(path), api(path + "/comments"), api(path + "/history"),
  ]);
  if (version !== viewVersion || !user) return;
  renderBug(bug);
  renderEntries("comments-list", comments, "No comments yet.", (comment) => comment.content);
  renderEntries("history-list", history, "No history recorded.", (entry) => {
    const name = historyLabels[entry.action] || entry.action;
    const before = entry.old_value ?? "—";
    const after = entry.new_value ?? "—";
    return entry.action === "CREATED" ? name : name + ": " + before + " → " + after;
  });
  byId("detail-content").hidden = false;
}

async function openBug(id) {
  message();
  activeBugId = id;
  byId("detail-content").hidden = true;
  byId("detail-title").textContent = "Loading bug…";
  byId("comment-form").reset();
  const version = showView("detail");
  try {
    await refreshDetail(id, version);
  } catch (error) {
    if (version === viewVersion) byId("detail-title").textContent = "Bug details";
    if (version === viewVersion || !user) message(error.message, true);
  }
}

function renderCounts(id, counts) {
  const rows = Object.entries(counts).map(([name, count]) => {
    const row = document.createElement("div");
    row.append(element("dt", label(name)), element("dd", count));
    return row;
  });
  byId(id).replaceChildren(...rows);
}

async function loadDashboard() {
  const version = viewVersion;
  const state = byId("dashboard-state");
  byId("dashboard-content").hidden = true;
  state.hidden = false;
  state.textContent = "Loading summary…";
  try {
    const summary = await api("/dashboard/summary");
    if (version !== viewVersion) return;
    byId("dashboard-total").textContent = summary.total;
    renderCounts("status-counts", summary.by_status);
    renderCounts("priority-counts", summary.by_priority);
    byId("dashboard-content").hidden = false;
    state.hidden = true;
  } catch (error) {
    if (version === viewVersion) state.textContent = error.message;
    else if (!user && view === "auth") message(error.message, true);
  }
}

byId("status-filter").append(...Object.keys(transitions).map(option));
byId("priority-filter").append(...priorities.map(option));
byId("bug-priority").append(...priorities.map(option));
byId("bug-priority").querySelector('[value="MEDIUM"]').defaultSelected = true;

document.querySelectorAll("[data-view]").forEach((button) => {
  button.addEventListener("click", () => navigate(button.dataset.view));
});
byId("show-register").addEventListener("click", () => { message(); showAuth(true); });
byId("show-login").addEventListener("click", () => { message(); showAuth(); });
byId("sign-out").addEventListener("click", () => { endSession(); message(); });
byId("previous-page").addEventListener("click", () => loadBugs(page - 1));
byId("next-page").addEventListener("click", () => loadBugs(page + 1));

onSubmit("login-form", async (body, form) => {
  const login = await api("/auth/login", { method: "POST", body, authenticated: false });
  token = login.access_token;
  localStorage.setItem(tokenKey, token);
  form.reset();
  await startSession();
});
onSubmit("register-form", async (body, form) => {
  await api("/auth/register", { method: "POST", body, authenticated: false });
  form.reset();
  showAuth();
  byId("login-form").elements.email.value = body.email;
  message("Account created. Sign in to continue.");
});
onSubmit("filters", async (values) => {
  filters = new URLSearchParams();
  for (const [key, value] of Object.entries(values)) {
    if (value.trim()) filters.set(key, value.trim());
  }
  page = 1;
  await loadBugs(page);
});
onSubmit("create-form", async (body, form) => {
  const version = viewVersion;
  const bug = await api("/bugs", { method: "POST", body });
  if (viewVersion !== version) return;
  form.reset();
  await openBug(bug.id);
});
onSubmit("status-form", async (body) => {
  const id = activeBugId;
  const version = viewVersion;
  const bug = await api("/bugs/" + id + "/status", { method: "PATCH", body });
  if (version !== viewVersion) return;
  renderBug(bug);
  await refreshDetail(id, version);
  if (version === viewVersion) message("Status updated.");
});
onSubmit("comment-form", async (body, form) => {
  const id = activeBugId;
  const version = viewVersion;
  await api("/bugs/" + id + "/comments", { method: "POST", body });
  if (version !== viewVersion) return;
  form.reset();
  await refreshDetail(id, version);
  if (version === viewVersion) message("Comment posted.");
});

if (token) startSession().catch((error) => message(error.message, true));
