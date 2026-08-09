const els = {
  select: document.getElementById("candidate-select"),
  card: document.getElementById("candidate-card"),
  transcript: document.getElementById("transcript"),
  progress: document.getElementById("progress"),
  coverage: document.getElementById("coverage"),
  feedback: document.getElementById("feedback"),
  composer: document.getElementById("composer"),
  message: document.getElementById("message"),
  send: document.getElementById("send"),
  start: document.getElementById("start"),
  meta: document.getElementById("engine-meta"),
};

let sessionId = null;
let busy = false;

const esc = (value) =>
  String(value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;",
    "<": "&lt;",
    ">": "&gt;",
    '"': "&quot;",
    "'": "&#39;",
  })[ch]);

async function api(path, options) {
  const response = await fetch(path, options);
  const body = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(body.detail || `${response.status} ${response.statusText}`);
  return body;
}

function bubble(role, text) {
  const div = document.createElement("div");
  div.className = `bubble ${role === "agent" ? "agent" : "user"}`;
  div.innerHTML = `<span class="who">${role === "agent" ? "Interviewer" : "You"}</span>${esc(text)}`;
  els.transcript.appendChild(div);
  els.transcript.scrollTop = els.transcript.scrollHeight;
}

function missionTag(mission) {
  if (mission.skipped) return ["miss", "skipped"];
  if (mission.passed === false) return ["miss", "failed"];
  if ((mission.attempts || 1) >= 3) return ["retry", `${mission.attempts} tries`];
  return ["pass", `${mission.attempts || 1} try`];
}

async function renderCandidate(id) {
  const candidate = await api(`/api/candidates/${id}`);
  const member = candidate.member;
  const signals = candidate.signals || {};
  els.card.innerHTML = `
    <div class="row"><span>${esc(member.name)}</span><strong>${esc(member.id)}</strong></div>
    <div class="row"><span>${esc(member.jobRole)}</span><strong>${esc(member.yearsExperience)} yrs</strong></div>
    <div class="row"><span>${esc(member.education)}</span><strong>${esc(member.status)}</strong></div>
    <div class="row"><span>commit days</span><strong>${esc(signals.commitDays ?? "-")}</strong></div>
    <div class="row"><span>first-try passes</span><strong>${esc(signals.missionsFirstTry ?? "-")}/${esc(signals.missionsCompleted ?? "-")}</strong></div>
    <ul class="missions">${candidate.missions
      .map((mission) => {
        const [cls, label] = missionTag(mission);
        return `<li><span class="tag ${cls}">${esc(label)}</span><span>D${esc(mission.day)} ${esc(mission.title || "")}</span></li>`;
      })
      .join("")}</ul>`;
  return candidate;
}

function renderProgress(data) {
  const progress = data.progress;
  if (!progress) return;
  els.progress.textContent =
    `${progress.questionsAsked} question(s) asked · ${progress.daysCovered.length} day(s) covered` +
    (progress.currentTopic ? ` · now on day ${progress.currentDay}: ${progress.currentTopic}` : "");
  els.coverage.innerHTML = (data.coverage || [])
    .map(
      (item) =>
        `<li><span>D${esc(item.day)} ${esc(item.title)}</span><strong>${esc(item.questionsAsked)}q · ${
          item.score === null || item.score === undefined ? "–" : `${esc(item.score)}/5`
        }</strong></li>`
    )
    .join("");
}

function renderFeedback(feedback) {
  const list = (items) => `<ul>${items.map((item) => `<li>${esc(item)}</li>`).join("")}</ul>`;
  els.feedback.innerHTML = `
    <h3>Interview feedback</h3>
    <p>${esc(feedback.summary)}</p>
    <h4>Strengths</h4>${list(feedback.strengths)}
    <h4>Gaps</h4>${list(feedback.gaps)}
    <h4>Next steps</h4>${list(feedback.next)}`;
  els.feedback.classList.remove("hidden");
}

function setBusy(state, done = false) {
  busy = state;
  els.send.disabled = state || done || !sessionId;
  // left editable while a turn is in flight so keystrokes are never dropped
  els.message.disabled = done || !sessionId;
  els.start.disabled = state;
  els.start.textContent = state ? "…" : sessionId ? "Restart interview" : "Start interview";
}

async function startInterview() {
  const candidateId = els.select.value;
  if (!candidateId) return;
  setBusy(true);
  els.transcript.innerHTML = "";
  els.feedback.classList.add("hidden");
  els.coverage.innerHTML = "";
  try {
    const candidate = await api(`/api/candidates/${candidateId}`);
    sessionId = `${candidateId}-${Date.now()}`;
    const data = await api("/api/interview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sessionId, candidate }),
    });
    bubble("agent", data.reply);
    renderProgress(data);
    setBusy(false);
    els.message.focus();
  } catch (error) {
    bubble("agent", `Could not start the interview: ${error.message}`);
    sessionId = null;
    setBusy(false);
  }
}

async function sendAnswer(event) {
  event.preventDefault();
  const text = els.message.value.trim();
  if (!sessionId || busy) return;
  if (!text) {
    els.message.value = "";
    return;
  }
  bubble("user", text);
  els.message.value = "";
  setBusy(true);
  try {
    const data = await api("/api/interview", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ sessionId, message: text }),
    });
    bubble("agent", data.reply);
    renderProgress(data);
    if (data.done && data.feedback) renderFeedback(data.feedback);
    setBusy(false, data.done);
  } catch (error) {
    bubble("agent", `Error: ${error.message}`);
    setBusy(false);
  }
}

async function init() {
  els.composer.addEventListener("submit", sendAnswer);
  els.start.addEventListener("click", startInterview);
  els.message.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      els.composer.requestSubmit();
    }
  });
  els.select.addEventListener("change", () => renderCandidate(els.select.value));

  try {
    const health = await api("/api/health");
    els.meta.textContent =
      health.mode === "openai"
        ? `LLM: ${health.model} · ${health.curriculumDays} curriculum days`
        : `deterministic mode (no LLM key) · ${health.curriculumDays} curriculum days`;
  } catch {
    els.meta.textContent = "backend unreachable";
  }

  const { candidates } = await api("/api/candidates");
  els.select.innerHTML = candidates
    .map((c) => `<option value="${esc(c.id)}">${esc(c.id)} — ${esc(c.name)} (${esc(c.jobRole)})</option>`)
    .join("");
  if (candidates.length) await renderCandidate(candidates[0].id);
}

init();
