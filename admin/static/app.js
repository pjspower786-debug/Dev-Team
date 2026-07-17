const state = { project: null, projects: [] };

async function api(path, options = {}) {
  const res = await fetch(`/api${path}`, options);
  if (!res.ok) {
    const body = await res.json().catch(() => ({}));
    throw new Error(body.detail || `Request failed: ${res.status}`);
  }
  return res.json();
}

function showToast(message, isError = false) {
  const toast = document.getElementById("toast");
  toast.textContent = message;
  toast.className = "toast" + (isError ? " error" : "");
  setTimeout(() => toast.classList.add("hidden"), 3200);
}

function escapeHtml(str) {
  const div = document.createElement("div");
  div.textContent = str ?? "";
  return div.innerHTML;
}

function formatTime(unixSeconds) {
  if (!unixSeconds) return "—";
  return new Date(unixSeconds * 1000).toLocaleString();
}

// --- Tabs ---
document.querySelectorAll(".tab").forEach(tab => {
  tab.addEventListener("click", () => {
    document.querySelectorAll(".tab").forEach(t => t.classList.remove("active"));
    document.querySelectorAll(".panel").forEach(p => p.classList.remove("active"));
    tab.classList.add("active");
    document.getElementById(`panel-${tab.dataset.tab}`).classList.add("active");
    refreshActivePanel(tab.dataset.tab);
  });
});

// --- Project selector ---
async function loadProjects() {
  const data = await api("/projects");
  state.projects = data.projects;
  const select = document.getElementById("project");
  select.innerHTML = state.projects.map(p => `<option value="${p}">${p}</option>`).join("");
  if (state.projects.length) {
    state.project = state.projects[0];
    select.value = state.project;
  }
  select.addEventListener("change", () => {
    state.project = select.value;
    refreshAll();
  });
}

async function refreshActivePanel(tab) {
  if (!state.project) return;
  if (tab === "overview") return loadOverview();
  if (tab === "approvals") return loadApprovals();
  if (tab === "tasks") return loadTasks();
  if (tab === "agents") return loadAgents();
  if (tab === "memory") return loadMemory();
}

async function refreshAll() {
  const activeTab = document.querySelector(".tab.active")?.dataset.tab || "overview";
  await refreshActivePanel(activeTab);
  await updateApprovalBadge();
}

async function updateApprovalBadge() {
  if (!state.project) return;
  const data = await api(`/projects/${state.project}/approvals`);
  const pending = data.approvals.filter(a => a.status === "pending");
  const badge = document.getElementById("approvalBadge");
  if (pending.length) {
    badge.textContent = pending.length;
    badge.classList.remove("hidden");
  } else {
    badge.classList.add("hidden");
  }
}

// --- Overview ---
function taskRowHtml(task) {
  return `
    <div class="row">
      <span class="status-dot ${task.state}"></span>
      <span class="row-id">${escapeHtml(task.task_id)}</span>
      <span class="row-meta">${escapeHtml(task.task_type || "")}</span>
      <span class="row-state">${escapeHtml(task.state)}</span>
    </div>`;
}

async function loadOverview() {
  const data = await api(`/projects/${state.project}/overview`);
  const counts = data.state_counts || {};
  document.getElementById("statTotal").textContent = data.task_count;
  document.getElementById("statPending").textContent = data.pending_approvals.length;
  document.getElementById("statBlocked").textContent = counts.blocked || 0;
  document.getElementById("statDone").textContent = (counts.approved || 0) + (counts.shipped || 0);

  const list = document.getElementById("recentTasks");
  list.innerHTML = data.recent_tasks.length
    ? data.recent_tasks.map(taskRowHtml).join("")
    : `<div class="empty">No tasks recorded yet for this project.</div>`;
}

// --- Approvals ---
async function loadApprovals() {
  const data = await api(`/projects/${state.project}/approvals`);
  const pending = data.approvals.filter(a => a.status === "pending");
  const container = document.getElementById("approvalsList");

  if (!pending.length) {
    container.innerHTML = `<div class="empty">Nothing waiting on you right now.</div>`;
    return;
  }

  container.innerHTML = pending.map(a => `
    <div class="approval-item" data-task-id="${escapeHtml(a.task_id)}">
      <div class="row-id">${escapeHtml(a.task_id)} <span class="row-meta">(${escapeHtml(a.task_type)})</span></div>
      <div class="approval-summary">${escapeHtml(a.summary)}</div>
      <div class="approval-actions">
        <button class="action approve">Approve</button>
        <button class="action reject">Reject</button>
      </div>
    </div>`).join("");

  container.querySelectorAll(".approval-item").forEach(item => {
    const taskId = item.dataset.taskId;
    item.querySelector(".approve").addEventListener("click", () => decide(taskId, "approve"));
    item.querySelector(".reject").addEventListener("click", () => decide(taskId, "reject"));
  });
}

async function decide(taskId, action) {
  try {
    await api(`/projects/${state.project}/approvals/${taskId}/${action}?decided_by=admin-ui`, { method: "POST" });
    showToast(`${action === "approve" ? "Approved" : "Rejected"} ${taskId}`);
    await loadApprovals();
    await updateApprovalBadge();
  } catch (err) {
    showToast(err.message, true);
  }
}

// --- All tasks ---
async function loadTasks() {
  const data = await api(`/projects/${state.project}/tasks`);
  const list = document.getElementById("allTasks");
  list.innerHTML = data.tasks.length
    ? data.tasks.map(taskRowHtml).join("")
    : `<div class="empty">No tasks yet.</div>`;
}

// --- Agents ---
async function loadAgents() {
  const data = await api("/agents");
  const list = document.getElementById("agentsList");
  list.innerHTML = data.agents.map(a => `
    <div class="row">
      <span class="status-dot ${a.implemented ? "implemented" : "stub"}"></span>
      <span class="row-id">${escapeHtml(a.id)}</span>
      <span class="row-meta">${escapeHtml(a.owner)}</span>
      <span class="agent-caps">${(a.capabilities || []).join(", ") || "no capabilities declared"}</span>
      <span class="row-state">${a.implemented ? "implemented" : "stub"}</span>
    </div>`).join("");
}

// --- Memory ---
async function loadMemory() {
  const data = await api(`/projects/${state.project}/overview`);
  document.getElementById("memorySummary").textContent = data.memory_summary;
}

// --- Boot ---
(async function init() {
  try {
    await loadProjects();
    await refreshAll();
  } catch (err) {
    showToast(`Failed to load: ${err.message}`, true);
  }
})();
