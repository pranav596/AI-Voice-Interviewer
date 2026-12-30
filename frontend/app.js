const $ = (id) => document.getElementById(id);
const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;

let interview = null;
let recognition = null; // not null while the microphone is on
let resumeText = null; // kept only in this tab's memory
let resumeLoading = false;
let chart = null;
let points = [];

// A random ID keeps your history separate from other visitors. It is not a login.
function clientId() {
  let id = null;
  try { id = localStorage.getItem("clientId"); } catch {}
  if (!id) {
    id = Array.from(crypto.getRandomValues(new Uint8Array(16)), (b) => b.toString(16).padStart(2, "0")).join("");
    try { localStorage.setItem("clientId", id); } catch {}
  }
  return id;
}
const CLIENT_ID = clientId();

async function request(path, options = {}) {
  const response = await fetch("/api" + path, {
    ...options,
    headers: { "X-Client-Id": CLIENT_ID, ...options.headers },
  });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    throw new Error(typeof data.detail === "string" ? data.detail : "Something went wrong.");
  }
  return response;
}

async function api(path, method = "GET", body) {
  const response = await request(path, {
    method,
    headers: { "Content-Type": "application/json" },
    body: body ? JSON.stringify(body) : undefined,
  });
  return response.status === 204 ? null : response.json();
}

// Runs an action and shows any error. The button is disabled to stop double clicks.
async function run(button, action) {
  $("error").hidden = true;
  if (button) button.disabled = true;
  try {
    await action();
  } catch (error) {
    $("error").textContent = error.message;
    $("error").hidden = false;
  } finally {
    if (button) button.disabled = false;
  }
}

function show(section) {
  for (const id of ["setup", "interview", "report"]) $(id).hidden = id !== section;
}

function openTab(name) {
  stopListening();
  window.speechSynthesis?.cancel();
  $("error").hidden = true;
  for (const view of document.querySelectorAll("[data-view]")) view.hidden = view.dataset.view !== name;
  for (const button of document.querySelectorAll("[data-tab]")) {
    if (button.dataset.tab === name) button.setAttribute("aria-current", "page");
    else button.removeAttribute("aria-current");
  }
  if (name === "history") run(null, loadHistory);
  if (name === "progress") run(null, loadProgress);
}

/* ---------- Resume ---------- */
function updateStart() {
  $("start").disabled = resumeLoading || Boolean(resumeText && !$("consent").checked);
}

function clearResume() {
  resumeText = null;
  $("resume").value = "";
  $("resume-text").textContent = "";
  $("consent").checked = false;
  $("resume-info").hidden = true;
  updateStart();
}

async function uploadResume() {
  const file = $("resume").files[0];
  if (!file) return clearResume();
  resumeText = null;
  resumeLoading = true;
  $("consent").checked = false;
  $("resume-info").hidden = true;
  $("resume").disabled = true;
  updateStart();
  await run(null, async () => {
    try {
      if (file.size > 2 * 1024 * 1024) throw new Error("The PDF must be 2 MB or smaller.");
      const response = await request("/resume", {
        method: "POST",
        headers: { "Content-Type": "application/pdf" },
        body: file,
      });
      resumeText = (await response.json()).text;
      $("resume-status").textContent = `Resume read: ${resumeText.length} characters.`;
      $("resume-text").textContent = resumeText;
      $("resume-info").hidden = false;
    } catch (error) {
      $("resume").value = "";
      throw error;
    }
  });
  resumeLoading = false;
  $("resume").disabled = false;
  updateStart();
}

/* ---------- Voice ---------- */
function speak(text) {
  if (!window.speechSynthesis) return;
  speechSynthesis.cancel();
  const utterance = new SpeechSynthesisUtterance(text);
  utterance.lang = "en-IN";
  speechSynthesis.speak(utterance);
}

function stopListening() {
  if (!recognition) return;
  recognition.onresult = recognition.onend = recognition.onerror = null;
  recognition.abort();
  recognition = null;
  micLabel();
}

function micLabel() {
  $("mic").textContent = recognition ? "Stop speaking" : "Start speaking";
  $("mic").classList.toggle("listening", Boolean(recognition));
}

function startListening() {
  speechSynthesis?.cancel(); // so the microphone does not hear the question
  const before = $("answer").value.trim();
  recognition = new Recognition();
  recognition.lang = "en-IN";
  recognition.continuous = true;
  recognition.interimResults = true;
  recognition.onresult = (event) => {
    const heard = Array.from(event.results, (r) => r[0].transcript).join(" ");
    $("answer").value = `${before} ${heard}`.trim().slice(0, 4000);
  };
  recognition.onerror = (event) => {
    if (event.error === "no-speech" || event.error === "aborted") return;
    $("error").textContent = `Microphone problem (${event.error}). You can type your answer.`;
    $("error").hidden = false;
  };
  recognition.onend = () => { recognition = null; micLabel(); };
  recognition.start();
  micLabel();
}

/* ---------- Screens ---------- */
function render(data) {
  openTab("practice");
  interview = data;
  if (data.current) {
    show("interview");
    $("progress-label").textContent = `Question ${data.turns.length} of ${data.total_questions}` +
      (data.used_resume ? " · based on your resume" : "");
    $("bar").max = data.total_questions;
    $("bar").value = data.turns.length - 1;
    $("question").textContent = data.current.question;
    $("answer").value = "";
    speak(data.current.question);
  } else {
    show("report");
    renderReport(data);
  }
}

function add(parent, tag, text) {
  const element = document.createElement(tag);
  element.textContent = text; // textContent, never innerHTML: AI text is untrusted
  parent.append(element);
  return element;
}

function renderReport({ report, turns }) {
  const box = $("report-body");
  box.replaceChildren();
  if (report.overall !== null) add(box, "h3", `Overall: ${report.overall}/10`);
  for (const [name, score] of Object.entries(report.scores)) add(box, "p", `${name}: ${score}/10`);
  add(box, "p", report.summary);
  for (const [title, items] of [["Strengths", report.strengths], ["To improve", report.improvements]]) {
    if (!items.length) continue;
    add(box, "h3", title);
    const list = add(box, "ul", "");
    items.forEach((item) => add(list, "li", item));
  }
  add(box, "h3", "Transcript");
  for (const turn of turns) {
    add(box, "p", `Q: ${turn.question}`);
    add(box, "p", `A: ${turn.answer}`);
  }
}

async function loadHistory() {
  const rows = await api("/interviews");
  const list = $("history");
  list.replaceChildren();
  if (!rows.length) add(list, "li", "Nothing yet.");
  for (const row of rows) {
    const item = add(list, "li", "");
    const status = !row.finished ? "resume" : row.overall === null ? "done" : `${row.overall}/10`;
    const date = new Date(row.created_at).toLocaleDateString();
    const open = add(item, "button", `${row.role} · ${date} · ${status}`);
    const remove = add(item, "button", "Delete");
    open.className = remove.className = "secondary";
    open.onclick = () => run(open, async () => render(await api(`/interviews/${row.id}`)));
    remove.onclick = () => run(remove, async () => {
      await api(`/interviews/${row.id}`, "DELETE");
      await loadHistory();
    });
  }
}

/* ---------- Progress graph ---------- */
const SERIES = [
  ["overall", "Overall", "#6366f1", "circle"],
  ["technical", "Technical", "#d97706", "rect"],
  ["communication", "Communication", "#059669", "triangle"],
  ["structure", "Structure", "#db2777", "rectRot"],
];

function drawChart() {
  const role = $("role-filter").value;
  const rows = points.filter((p) => !role || p.role === role);
  $("chart-empty").hidden = rows.length > 0;
  document.querySelector(".chart").hidden = rows.length === 0;

  $("stats").replaceChildren();
  if (rows.length) {
    const scores = rows.map((r) => r.overall);
    const change = scores.at(-1) - scores[0];
    for (const [label, value] of [
      ["Scored interviews", rows.length],
      ["Latest overall", `${scores.at(-1)}/10`],
      ["Best overall", `${Math.max(...scores)}/10`],
      ["Change since first", `${change > 0 ? "+" : ""}${change}`],
    ]) {
      const card = add($("stats"), "div", label);
      add(card, "strong", value);
    }
  }

  chart?.destroy();
  chart = null;
  if (!window.Chart) return;
  const style = getComputedStyle(document.documentElement);
  const color = style.getPropertyValue("--muted").trim();
  const grid = style.getPropertyValue("--border").trim();
  chart = new Chart($("chart"), {
    type: "line",
    data: {
      labels: rows.map((r, i) => `#${i + 1} ${new Date(r.created_at).toLocaleDateString()}`),
      datasets: SERIES.map(([key, label, line, pointStyle]) => ({
        label, pointStyle, data: rows.map((r) => r[key]),
        borderColor: line, backgroundColor: line, pointRadius: 5,
      })),
    },
    options: {
      maintainAspectRatio: false,
      interaction: { mode: "index", intersect: false },
      scales: {
        y: { min: 0, max: 10, ticks: { color }, grid: { color: grid } },
        x: { ticks: { color }, grid: { color: grid } },
      },
      plugins: { legend: { labels: { color, usePointStyle: true } } },
    },
  });
}

async function loadProgress() {
  points = await api("/progress");
  const select = $("role-filter");
  const previous = select.value;
  select.replaceChildren(new Option("All roles", ""));
  for (const role of new Set(points.map((p) => p.role))) select.add(new Option(role, role));
  if ([...select.options].some((o) => o.value === previous)) select.value = previous;
  drawChart();
}

/* ---------- PDF ---------- */
async function downloadReport() {
  const offset = -new Date().getTimezoneOffset();
  const response = await request(`/interviews/${interview.id}/report.pdf?offset_minutes=${offset}`);
  const link = document.createElement("a");
  link.href = URL.createObjectURL(await response.blob());
  link.download = `interview-report-${interview.id}.pdf`;
  document.body.append(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(link.href), 10000);
}

function home() {
  openTab("practice");
  show("setup");
}

/* ---------- Buttons ---------- */
$("setup-form").addEventListener("submit", (event) => {
  event.preventDefault();
  if (resumeLoading || (resumeText && !$("consent").checked)) return;
  run(event.submitter, async () => {
    const data = await api("/interviews", "POST", {
      role: $("role").value,
      level: $("level").value,
      kind: $("kind").value,
      total_questions: Number($("total").value),
      candidate_name: $("name").value,
      resume_text: resumeText,
    });
    clearResume();
    render(data);
  });
});

$("submit").onclick = () => run($("submit"), async () => {
  stopListening();
  const answer = $("answer").value.trim();
  if (!answer) throw new Error("Say or type an answer first.");
  $("mic").disabled = true;
  try {
    render(await api(`/interviews/${interview.id}/answers`, "POST", {
      turn_id: interview.current.turn_id,
      answer,
    }));
  } finally {
    $("mic").disabled = !Recognition;
  }
});

$("mic").onclick = () => (recognition ? stopListening() : startListening());
$("replay").onclick = () => { stopListening(); speak(interview.current.question); };
$("quit").onclick = home;
$("again").onclick = home;
$("download").onclick = () => run($("download"), downloadReport);
$("resume").onchange = uploadResume;
$("resume-remove").onclick = clearResume;
$("consent").onchange = updateStart;
$("role-filter").onchange = drawChart;
for (const button of document.querySelectorAll("[data-tab]")) {
  button.onclick = () => openTab(button.dataset.tab);
}

if (!Recognition) {
  $("mic").disabled = true;
  $("notice").textContent = "This browser cannot do speech-to-text. Use Chrome or Edge, or type your answers.";
  $("notice").hidden = false;
}

run(null, async () => {
  const { demo_mode } = await api("/health");
  if (demo_mode) {
    $("notice").textContent = "Demo mode: fixed questions, no AI scores, resume ignored. Add an API key to enable AI.";
    $("notice").hidden = false;
  }
});
home();
