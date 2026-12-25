/* Assistant tasks: example prompts and live progress (same-origin polling, text-only DOM updates). */
(function () {
  "use strict";

  document.querySelectorAll("[data-task-form]").forEach(function (form) {
    var field = form.querySelector("textarea");
    form.querySelectorAll("[data-example]").forEach(function (chip) {
      chip.addEventListener("click", function () {
        if (!field) return;
        field.value = chip.getAttribute("data-example");
        field.focus();
      });
    });
  });

  var root = document.querySelector("[data-task-progress]");
  if (!root) return;
  var url = root.getAttribute("data-url");
  var initial = root.getAttribute("data-status");
  var live = ["PLANNED", "RUNNING"];
  if (live.indexOf(initial) === -1) return;

  var statusEl = root.querySelector("[data-task-status]");
  var logEl = root.querySelector("[data-log]");
  var note = root.querySelector("[data-live-note]");
  var polls = 0;
  var delay = 1200;

  function seenIds() {
    var ids = {};
    logEl.querySelectorAll("[data-log-id]").forEach(function (item) { ids[item.getAttribute("data-log-id")] = true; });
    return ids;
  }

  function addLog(entry) {
    var item = document.createElement("li");
    item.className = "log-" + String(entry.level || "info").toLowerCase();
    item.setAttribute("data-log-id", String(entry.id));
    var time = document.createElement("time");
    time.setAttribute("datetime", entry.at);
    var at = new Date(entry.at);
    time.textContent = isNaN(at) ? "" : at.toTimeString().slice(0, 8);
    var agent = document.createElement("span");
    agent.className = "agent-log-agent";
    agent.textContent = entry.agent;
    var text = document.createElement("span");
    text.textContent = entry.message;
    item.append(time, " ", agent, " ", text);
    logEl.appendChild(item);
  }

  function apply(state) {
    if (statusEl) {
      statusEl.textContent = state.status_label;
      statusEl.className = "status agent-status-" + state.status.toLowerCase();
    }
    state.steps.forEach(function (step) {
      var row = root.querySelector('[data-step="' + step.position + '"]');
      if (!row) return;
      row.className = "agent-step step-" + step.status.toLowerCase();
      var badge = row.querySelector("[data-step-status]");
      if (badge) badge.textContent = step.status_label;
    });
    if (logEl) {
      var ids = seenIds();
      state.logs.forEach(function (entry) { if (!ids[String(entry.id)]) addLog(entry); });
    }
  }

  function poll() {
    polls += 1;
    fetch(url, { credentials: "same-origin", headers: { Accept: "application/json" }, cache: "no-store" })
      .then(function (response) { if (!response.ok) throw new Error("HTTP " + response.status); return response.json(); })
      .then(function (state) {
        apply(state);
        if (live.indexOf(state.status) === -1) {
          // Approval cards, comparison and results are rendered by the server.
          window.location.reload();
          return;
        }
        // Back off while the task is only queued; keep it quick once it is running.
        delay = state.status === "PLANNED" ? Math.min(delay * 1.5, 8000) : 1200;
        if (polls < 400) window.setTimeout(poll, delay);
        else if (note) note.textContent = "Refresh the page to see more progress.";
      })
      .catch(function () {
        delay = Math.min(delay * 2, 10000);
        if (polls < 400) window.setTimeout(poll, delay);
      });
  }

  if (note) note.hidden = false;
  window.setTimeout(poll, 600);
})();
