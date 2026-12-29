// A folded part of the form says in its heading what it holds, so that it can stay closed.
const MOST_NAMES = 5;
for (const fold of document.querySelectorAll("[data-says]")) {
  const line = fold.querySelector("summary span");
  const valueOf = (_, name) => {
    const fields = [...fold.querySelectorAll(`[name="${name}"]`)];
    const [field] = fields;
    if (field.type !== "checkbox") return field.selectedOptions?.[0].text ?? field.value;
    const chosen = fields.filter((it) => it.checked);
    if (chosen.length === fields.length) return `All ${fields.length}`;
    if (!chosen.length) return `None of ${fields.length}`;
    const names = chosen.map((it) => it.nextSibling.firstChild.textContent.trim().split(",")[0]);
    const rest = names.length - MOST_NAMES;
    const shown = names.slice(0, MOST_NAMES).join(", ") + (rest > 0 ? `, and ${rest} more` : "");
    return `${chosen.length} of ${fields.length}. ${shown}`;
  };
  const say = () => {
    line.textContent = fold.dataset.says
      .replace(/\$\{(\w+)\}/g, (_, name) => "$" + Number(valueOf(_, name)).toFixed(2))
      .replace(/\{(\w+)\}/g, valueOf);
  };
  fold.addEventListener("input", say);
  say();
}

// These buttons tick several parts at once. The one for a second round sets the rest of it too.
for (const button of document.querySelectorAll("[data-tick]")) {
  button.hidden = false;
  button.addEventListener("click", () => {
    const { tick, runs: repeats } = button.dataset;
    const wanted = tick.split(" ");
    const task = button.closest(".more");
    for (const part of task.querySelectorAll("[name=part]")) {
      part.checked = tick === "*" || wanted.includes(part.value);
    }
    task.querySelector("[data-says]").dispatchEvent(new Event("input"));
    if (!repeats) return;
    task.querySelector("[name=only]").checked = false;
    const field = document.getElementById("runs");
    field.value = repeats;
    field.dispatchEvent(new Event("input", { bubbles: true }));
    const status = button.nextElementSibling;
    status.textContent = status.dataset.done;
  });
}
