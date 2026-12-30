// Turns the two skill fields into dropdowns that you can search. A folder can still be pasted.
// Without this script they stay plain fields, with the suggestions of the browser.
const skills = [...(document.getElementById("installed")?.options ?? [])].map(({ value, dataset }) => {
  const [, name, place] = value.match(/^(.*) \(([^()]*)\)$/) ?? [value, value, ""];
  return { value, name, place, about: dataset.about, words: value.toLowerCase() };
});
const isFolder = (typed) => typed.startsWith("~") || typed.includes("/");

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

function choicesFor(typed) {
  if (!typed) return { found: skills, said: `${skills.length} skills` };
  if (isFolder(typed)) {
    return { found: [{ value: typed, name: "Use this folder", place: typed }], said: "" };
  }
  const found = search(typed);
  const none = `No skill matches “${typed}”. You can also paste a folder.`;
  return { found, said: found.length ? `${found.length} of ${skills.length} skills` : none };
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
    this.#listen();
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
    return [...this.list.children].indexOf(target.closest("[role=option]"));
  }

  get isOpen() {
    return !this.popup.hidden;
  }

  open() {
    this.show("");
    this.input.select();
  }

  show(typed) {
    const { found, said } = choicesFor(typed);
    this.#choices = found;
    this.#active = -1;
    this.list.replaceChildren(...found.map((choice, index) => this.#option(choice, index)));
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
    this.list.children[this.#active]?.scrollIntoView({ block: "nearest" });
  }

  #option({ value, name, place, about }, index) {
    const option = element("div", { id: `${this.list.id}-${index}`, role: "option" });
    option.setAttribute("aria-selected", String(value === this.kept));
    option.append(element("b", {}, name), " ", element("span", {}, place));
    if (about) option.append(" ", element("small", {}, about));
    return option;
  }

  highlight(index) {
    this.list.children[this.#active]?.removeAttribute("data-on");
    this.#active = index;
    const option = this.list.children[index];
    if (!option) return this.input.removeAttribute("aria-activedescendant");
    this.input.setAttribute("aria-activedescendant", option.id);
    option.setAttribute("data-on", "");
  }

  close(value = this.kept) {
    this.kept = this.input.value = value;
    this.popup.hidden = true;
    this.input.setAttribute("aria-expanded", "false");
    this.highlight(-1);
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

if (skills.length) {
  document.querySelectorAll("input[list=installed]").forEach((input) => new Dropdown(input));
}
