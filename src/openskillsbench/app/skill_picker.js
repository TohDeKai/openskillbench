// Turns the two skill fields into dropdowns that you can search. A folder can still be pasted.
// Without this script they stay plain fields, with the suggestions of the browser.
const skills = [...(document.getElementById("installed")?.options ?? [])].map(({ value, dataset }) => {
  const [, name, place] = value.match(/^(.*) \(([^()]*)\)$/) ?? [value, value, ""];
  const fits = (dataset.fits ?? "").split(" ");
  return { value, name, place, fits, about: dataset.about, words: value.toLowerCase() };
});
const isFolder = (typed) => typed.startsWith("~") || typed.includes("/");
// What the chosen task says about the skills that fit it. Empty while no task is chosen.
const task = () => document.querySelector("[name=task]:checked")?.dataset ?? {};
const SIGN = document.getElementById("misfit-sign")?.content.firstElementChild;

function search(typed) {
  const asked = typed.toLowerCase();
  const words = asked.split(/\s+/);
  const rank = ({ name }) => {
    const at = name.toLowerCase().indexOf(asked);
    return at === 0 ? 0 : at > 0 ? 1 : 2;
  };
  return skills
    .filter((skill) => words.every((word) => skill.words.includes(word)))
    .sort((one, two) => rank(one) - rank(two));
}

// The skills whose name or description fits the task come first, under a heading of their own.
function grouped(found) {
  const { kind, fitting, fittingOne } = task();
  const fit = found.filter(({ fits }) => fits.includes(kind));
  if (!kind || !fit.length) return [{ found }];
  const rest = found.filter(({ fits }) => !fits.includes(kind));
  const first = { head: `${fit.length} ${fit.length === 1 ? fittingOne : fitting}`, found: fit };
  if (!rest.length) return [first];
  return [first, { head: `${rest.length} ${rest.length === 1 ? "other" : "others"}`, found: rest }];
}

function choicesFor(typed) {
  if (!typed) return { groups: grouped(skills), said: `${skills.length} skills` };
  if (isFolder(typed)) {
    const folder = { value: typed, name: "Use this folder", place: typed };
    return { groups: [{ found: [folder] }], said: "" };
  }
  const found = search(typed);
  const none = `No skill matches “${typed}”. You can also paste a folder.`;
  const said = found.length ? `${found.length} of ${skills.length} skills` : none;
  return { groups: grouped(found), said };
}

// Names and descriptions come from files on this computer, so they are only ever set as text.
function element(tag, attributes, text = "") {
  const made = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) made.setAttribute(name, value);
  made.textContent = text;
  return made;
}

class Dropdown {
  #choices = [];
  #rows = [];
  #active = -1;

  constructor(input) {
    this.input = input;
    this.kept = input.value;
    this.button = input.nextElementSibling;
    this.list = element("div", { id: `${input.id}-list`, role: "listbox", "aria-label": "Skills" });
    this.status = element("p", { role: "status" });
    this.popup = element("div", { class: "picks", hidden: "" });
    this.popup.append(this.list, this.status);
    input.parentNode.append(this.popup);
    input.removeAttribute("list");
    input.setAttribute("role", "combobox");
    input.setAttribute("aria-autocomplete", "list");
    input.setAttribute("aria-expanded", "false");
    input.setAttribute("aria-controls", this.list.id);
    this.button.hidden = false;
    this.#addHint();
    this.#listen();
  }

  // Beside the field, between a problem and the help, as DESIGN.md says.
  #addHint() {
    const { input } = this;
    this.hint = element("p", { id: `${input.id}-misfit`, class: "misfit", "aria-live": "polite" });
    (input.closest(".field").querySelector(".wrong") ?? input.parentNode).after(this.hint);
    const described = [this.hint.id, input.getAttribute("aria-describedby")];
    input.setAttribute("aria-describedby", described.filter(Boolean).join(" "));
    this.judge();
  }

  // Says so when the chosen skill does not seem made for the task. It never stops the form.
  judge() {
    const { kind, misfit } = task();
    const chosen = skills.find(({ value }) => value === this.input.value.trim());
    const isMisfit = kind && chosen && !chosen.fits.includes(kind);
    const sign = SIGN ? [SIGN.cloneNode(true)] : [];
    this.hint.replaceChildren(...(isMisfit ? [...sign, element("span", {}, misfit)] : []));
  }

  #listen() {
    const { input, button, list, popup } = this;
    input.addEventListener("click", () => this.isOpen || this.open());
    input.addEventListener("input", () => this.show(input.value.trim()));
    input.addEventListener("keydown", (event) => event.isComposing || this.press(event));
    // The field also loses focus when you go to another window, for example to copy a folder.
    input.addEventListener("blur", () => document.activeElement === input || this.leave());
    // A press on the button or the list must not take the focus out of the field.
    for (const it of [button, popup]) it.addEventListener("mousedown", (e) => e.preventDefault());
    button.addEventListener("click", () => {
      input.focus();
      if (this.isOpen) this.close();
      else this.open();
    });
    list.addEventListener("mousemove", ({ target }) => {
      const index = this.#indexOf(target);
      if (index >= 0 && index !== this.#active) this.highlight(index);
    });
    list.addEventListener("click", ({ target }) => {
      const index = this.#indexOf(target);
      if (index >= 0) this.close(this.#choices[index].value);
    });
  }

  #indexOf(target) {
    return this.#rows.indexOf(target.closest("[role=option]"));
  }

  get isOpen() {
    return !this.popup.hidden;
  }

  open() {
    this.show("");
    this.input.select();
  }

  show(typed) {
    const { groups, said } = choicesFor(typed);
    const found = groups.flatMap((group) => group.found);
    this.#choices = found;
    this.#rows = found.map((choice, index) => this.#option(choice, index));
    this.#active = -1;
    let next = 0;
    const parts = groups.map(({ head, found: those }, number) => {
      const rows = this.#rows.slice(next, (next += those.length));
      return head ? [this.#group(head, number, rows)] : rows;
    });
    this.list.replaceChildren(...parts.flat());
    this.status.textContent = said;
    this.status.hidden = !said;
    this.popup.hidden = false;
    this.input.setAttribute("aria-expanded", "true");
    this.list.scrollTop = 0;
    const chosen = found.findIndex(({ value }) => value === this.kept);
    this.highlight(typed && found.length ? 0 : chosen);
    this.#showActive();
    this.popup.scrollIntoView({ block: "nearest" });
  }

  // Not while the mouse moves: the list would slip away under it.
  #showActive() {
    this.#rows[this.#active]?.scrollIntoView({ block: "nearest" });
  }

  #group(head, number, rows) {
    const id = `${this.list.id}-head-${number}`;
    const group = element("div", { role: "group", "aria-labelledby": id });
    group.append(element("div", { id, class: "head", role: "presentation" }, head), ...rows);
    return group;
  }

  #option({ value, name, place, about }, index) {
    const option = element("div", { id: `${this.list.id}-${index}`, role: "option" });
    option.setAttribute("aria-selected", String(value === this.kept));
    option.append(element("b", {}, name), " ", element("span", {}, place));
    if (about) option.append(" ", element("small", {}, about));
    return option;
  }

  highlight(index) {
    this.#rows[this.#active]?.removeAttribute("data-on");
    this.#active = index;
    const option = this.#rows[index];
    if (!option) return this.input.removeAttribute("aria-activedescendant");
    this.input.setAttribute("aria-activedescendant", option.id);
    option.setAttribute("data-on", "");
  }

  close(value = this.kept) {
    this.kept = this.input.value = value;
    this.popup.hidden = true;
    this.input.setAttribute("aria-expanded", "false");
    this.highlight(-1);
    this.judge();
    this.input.dispatchEvent(new Event("change", { bubbles: true }));
  }

  // What was typed counts if it is empty, a folder, or the full name of one skill.
  leave() {
    const typed = this.input.value.trim();
    const asked = typed.toLowerCase();
    const named = skills.filter(({ words, name }) => [words, name.toLowerCase()].includes(asked));
    if (named.length === 1) this.close(named[0].value);
    else this.close(!typed || isFolder(typed) ? typed : this.kept);
  }

  move(step) {
    if (!this.isOpen) return this.open();
    const { length } = this.#choices;
    const from = this.#active < 0 && step < 0 ? 0 : this.#active;
    if (!length) return;
    this.highlight((from + step + length) % length);
    this.#showActive();
  }

  press(event) {
    const { key } = event;
    if (key === "ArrowDown" || key === "ArrowUp") {
      event.preventDefault();
      return this.move(key === "ArrowDown" ? 1 : -1);
    }
    if (!this.isOpen) return;
    const chosen = this.#choices[this.#active];
    if (key === "Enter" || key === "Escape") event.preventDefault();
    if (key === "Escape") this.close();
    if (key === "Enter" && chosen) this.close(chosen.value);
    // Tab takes the match only if something was typed. Otherwise it just goes on.
    if (key === "Tab" && chosen && this.input.value !== this.kept) this.close(chosen.value);
  }
}

const skillFields = [...document.querySelectorAll("input[list=installed]")];
const dropdowns = skills.length ? skillFields.map((input) => new Dropdown(input)) : [];
// Another task asks for other skills.
document.querySelector(".kinds")?.addEventListener("change", ({ target }) => {
  if (target.name !== "task") return;
  for (const field of skillFields) field.placeholder = target.dataset.choose;
  for (const dropdown of dropdowns) dropdown.judge();
});
