// A folded part of the form says in its heading what it holds, so that it can stay closed.
for (const fold of document.querySelectorAll("[data-says]")) {
  const line = fold.querySelector("summary span");
  const valueOf = (_, name) => {
    const fields = [...fold.querySelectorAll(`[name="${name}"]`)];
    const [field] = fields;
    if (field.type !== "checkbox") return field.selectedOptions?.[0].text ?? field.value;
    const chosen = fields.filter((it) => it.checked);
    const names = chosen.map((it) => it.parentNode.textContent.trim().split(",")[0]);
    return `${chosen.length} of ${fields.length}. ${names.join(", ")}`;
  };
  const say = () => {
    line.textContent = fold.dataset.says
      .replace(/\$\{(\w+)\}/g, (_, name) => "$" + Number(valueOf(_, name)).toFixed(2))
      .replace(/\{(\w+)\}/g, valueOf);
  };
  fold.addEventListener("input", say);
  say();
}
