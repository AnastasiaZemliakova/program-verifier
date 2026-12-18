const byId = id => document.getElementById(id);
const source = byId("source");
const example = byId("example");
const solver = byId("solver");
const run = byId("run");
const labels = {proved: "Доказано", failed: "Опровергнуто", unknown: "Неизвестно"};
const symbols = {proved: "✓", failed: "×", unknown: "?"};
let examples = [];
let revision = 0;
let markedLine = null;
let busy = false;
let rerun = false;
let activeSolver = "z3";
const drafts = {};
const satExample = `requires (p and q) or (not p and r)
ensures result
{
    if p then {
        result := q
    } else {
        result := r
    }
}`;

function escapeHtml(text) {
  return text.replaceAll("&", "&amp;").replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;").replaceAll('"', "&quot;");
}

// Highlight only known keywords and numbers. All source text is escaped.
function colorLine(line) {
  const pattern = /\b(requires|ensures|while|do|invariant|variant|if|then|else|skip|assert|assume|and|or|not|true|false|forall|exists)\b|\b\d+\b/g;
  let html = "";
  let end = 0;
  for (const match of line.matchAll(pattern)) {
    html += escapeHtml(line.slice(end, match.index));
    const kind = /^\d/.test(match[0]) ? "num" : "kw";
    html += '<span class="' + kind + '">' + escapeHtml(match[0]) + "</span>";
    end = match.index + match[0].length;
  }
  return html + escapeHtml(line.slice(end));
}

function renderEditor() {
  const lines = source.value.split("\n");
  byId("highlight").innerHTML = lines.map((line, i) =>
    '<div class="code-line' + (i + 1 === markedLine ? " marked" : "") + '">' +
    (colorLine(line) || " ") + "</div>").join("");
  byId("gutter").innerHTML = lines.map((_, i) =>
    '<div class="' + (i + 1 === markedLine ? "marked" : "") + '">' + (i + 1) + "</div>").join("");
  syncScroll();
}

function syncScroll() {
  byId("highlight").scrollTop = source.scrollTop;
  byId("highlight").scrollLeft = source.scrollLeft;
  byId("gutter").scrollTop = source.scrollTop;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}

function setVerdict(status, title, description) {
  byId("verdict").className = "verdict " + status;
  byId("symbol").textContent = symbols[status] || "–";
  byId("verdict-title").textContent = title;
  byId("description").textContent = description;
}

function resetResult() {
  markedLine = null;
  setVerdict("neutral", "Ожидание", "Запустите проверку программы.");
  byId("details").replaceChildren();
  byId("conditions").replaceChildren(element("p", "Условия появятся после проверки.", "empty"));
  byId("count").textContent = "";
  for (const id of ["total", "passed", "issues"]) byId(id).textContent = "—";
  renderEditor();
}

function goToLine(line) {
  markedLine = line;
  renderEditor();
  const lines = source.value.split("\n");
  const offset = lines.slice(0, line - 1).reduce((n, s) => n + s.length + 1, 0);
  source.focus();
  source.setSelectionRange(offset, offset + (lines[line - 1] || "").length);
  source.scrollTop = Math.max(0, (line - 3) * 26);
  syncScroll();
}

function lineButton(line) {
  const button = element("button", "Перейти к строке " + line, "link");
  button.addEventListener("click", () => goToLine(line));
  return button;
}

function showModel(model, container) {
  const entries = Object.entries(model || {});
  if (!entries.length) return;
  const box = element("div", undefined, "model");
  box.append(element("b", "Контрпример для условия"));
  box.append(element("div", entries.map(([name, value]) => name + " = " + value).join(", "), "values"));
  box.append(element("div", "Значения из модели решателя. Для инварианта это может быть состояние внутри цикла."));
  container.append(box);
}

function conditionName(name) {
  if (name.endsWith("_correctness")) return "Основное условие корректности";
  if (name.startsWith("loop_exit_")) return "Выход из цикла · " + name;
  if (name.startsWith("loop_invariant_")) return "Сохранение инварианта · " + name;
  return name;
}

function showResult(result) {
  const descriptions = {
    proved: "Все сгенерированные условия корректности доказаны.",
    failed: "Найдено условие корректности, которое не выполняется.",
    unknown: "Решатель не смог установить корректность всех условий."
  };
  setVerdict(result.status, labels[result.status], descriptions[result.status]);
  const details = byId("details");
  details.replaceChildren();
  if (result.status === "failed") {
    showModel(result.model, details);
    if (result.focus) {
      markedLine = result.focus;
      details.append(lineButton(result.focus));
    }
  } else if (result.status === "unknown" && result.reason) {
    details.append(element("p", result.reason));
  }
  const conditions = result.conditions;
  const passed = conditions.filter(c => c.status === "proved").length;
  byId("total").textContent = conditions.length;
  byId("passed").textContent = passed;
  byId("issues").textContent = conditions.length - passed;
  byId("count").textContent = "Всего " + conditions.length;
  const list = byId("conditions");
  list.replaceChildren();
  for (const condition of conditions) {
    const row = element("details", undefined, "condition");
    const summary = element("summary");
    summary.append(element("span", conditionName(condition.name), "condition-name"));
    summary.append(element("span", labels[condition.status], "status " + condition.status));
    const body = element("div", undefined, "condition-content");
    body.append(element("div", condition.formula, "formula"));
    if (condition.reason) body.append(element("p", condition.reason));
    if (condition.status === "failed") showModel(condition.model, body);
    if (condition.line) body.append(lineButton(condition.line));
    row.append(summary, body);
    list.append(row);
  }
  renderEditor();
}

async function verify() {
  if (busy) {
    rerun = true;
    return;
  }
  busy = true;
  const current = revision;
  run.disabled = true;
  run.textContent = "Проверка…";
  try {
    const response = await fetch("/api/verify", {
      method: "POST", headers: {"Content-Type": "application/json"},
      body: JSON.stringify({source: source.value, solver: byId("solver").value})
    });
    const result = await response.json();
    if (current !== revision) return;
    if (!response.ok) {
      setVerdict("unknown", "Ошибка проверки", result.error || "Не удалось выполнить проверку.");
      if (result.line) {
        markedLine = result.line;
        byId("details").append(lineButton(result.line));
        renderEditor();
      }
    } else {
      showResult(result);
    }
  } catch (error) {
    if (current === revision) setVerdict("unknown", "Нет соединения", "Проверьте, запущен ли локальный сервер.");
  } finally {
    busy = false;
    run.disabled = false;
    run.textContent = "Проверить программу";
    if (rerun) {
      rerun = false;
      verify();
    }
  }
}

function loadExample() {
  const item = examples[Number(example.value)];
  if (!item) return;
  revision++;
  source.value = item.source;
  source.scrollTop = 0;
  source.scrollLeft = 0;
  byId("filename").textContent = item.file;
  resetResult();
}

source.addEventListener("input", () => { revision++; resetResult(); });
source.addEventListener("scroll", syncScroll);
source.addEventListener("keydown", event => {
  if ((event.ctrlKey || event.metaKey) && event.key === "Enter") {
    event.preventDefault();
    verify();
  }
});
example.addEventListener("change", () => { loadExample(); verify(); });
solver.addEventListener("change", () => {
  // Keep the edited code when switching between solvers.
  drafts[activeSolver] = {
    source: source.value,
    filename: byId("filename").textContent,
    example: example.value
  };
  activeSolver = solver.value;
  byId("example-control").hidden = activeSolver === "prop";
  const draft = drafts[activeSolver];
  source.value = draft ? draft.source : satExample;
  byId("filename").textContent = draft ? draft.filename : "boolean.imp";
  if (draft) example.value = draft.example;
  source.scrollTop = 0;
  source.scrollLeft = 0;
  revision++;
  resetResult();
  verify();
});
run.addEventListener("click", verify);

async function start() {
  try {
    const response = await fetch("/api/examples");
    examples = await response.json();
    examples.forEach((item, index) => {
      const option = element("option", item.name);
      option.value = index;
      example.append(option);
    });
    example.value = "2";
    loadExample();
    verify();
  } catch (error) {
    setVerdict("unknown", "Нет соединения", "Проверьте, запущен ли локальный сервер.");
  }
}
start();
