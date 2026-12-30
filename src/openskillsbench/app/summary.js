// Says beside the form what is chosen so far. The names are only ever set as text.
const setup = document.forms[0];
const spots = Object.fromEntries(
  [...setup.querySelectorAll("[data-chosen]")].map((it) => [it.dataset.chosen, it]),
);
const chosenOf = (name) => setup.querySelector(`[name="${name}"]:checked`);

function skillsChosen() {
  const task = chosenOf("task");
  const isAlone = task?.closest(".choice").querySelector("[name=only]")?.checked;
  if (isAlone) return "No skill only";
  const names = ["skill_a", "skill_b"]
    .map((name) => setup.elements[name].value.trim().replace(/ \([^()]*\)$/, ""))
    .filter(Boolean);
  return names.length ? `${names.join(" and ")}, against no skill` : "";
}

function modelChosen() {
  const picked = chosenOf("model");
  const typed = { other: "name", local: "local_name" }[picked?.value];
  if (typed) return setup.elements[typed].value.trim();
  return picked?.closest(".pick").querySelector("strong").textContent ?? "";
}

function summarise() {
  const task = chosenOf("task")?.closest(".pick").querySelector("span").textContent.trim();
  const said = { skills: skillsChosen(), task, model: modelChosen() };
  for (const [what, spot] of Object.entries(spots)) {
    spot.textContent = said[what] || "Not chosen yet";
    spot.toggleAttribute("data-open", !said[what]);
  }
}
for (const change of ["input", "change", "click"]) setup.addEventListener(change, summarise);
summarise();
spots.skills.closest("dl").hidden = false;
