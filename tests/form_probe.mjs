// Uses the form in Chromium with real clicks and keys, and writes down what a person would see.
import { readFile } from "node:fs/promises";
import { openBrowser, wait } from "/opt/pages/browser.mjs";

const KEYS = { Enter: 13, Tab: 9, Escape: 27, ArrowUp: 38, ArrowDown: 40, Backspace: 8 };
const SEEN = `(() => {
  const field = document.querySelector("[role=combobox][aria-expanded=true]");
  const list = field && document.getElementById(field.getAttribute("aria-controls"));
  const on = field && document.getElementById(field.getAttribute("aria-activedescendant"));
  const box = list?.getBoundingClientRect(), row = on?.getBoundingClientRect();
  const read = (it) => it?.innerText.replace(/\\s+/g, " ").trim() ?? null;
  // An option is read as its name and place. What it is about comes apart from that.
  const readOption = (it) => it ? [...it.querySelectorAll("b, span")].map(read).join(" ") : null;
  const abouts = [...list?.querySelectorAll("[role=option] small") ?? []];
  const isBelow = (it) =>
    it.getBoundingClientRect().top >= it.parentNode.querySelector("b").getBoundingClientRect().bottom - 1;
  const styleOf = (it) => {
    const { fontSize, fontWeight, color } = getComputedStyle(it), { left, right } = it.getBoundingClientRect();
    return { size: parseFloat(fontSize), weight: Number(fontWeight), left, right,
      color: color.match(/\\d+/g).map(Number) };
  };
  const colorsOf = (it, name) => getComputedStyle(it)[name].match(/\\d+/g).map(Number);
  return {
    row: on && colorsOf(on, "backgroundColor"), ground: colorsOf(document.documentElement, "backgroundColor"),
    levels: abouts.map((it) => ["b", "small", "span"].map((tag) =>
      styleOf(it.parentNode.querySelector(tag)))),
    abouts: abouts.map((it) => it.textContent.trim()),
    aboutsFit: abouts.every((it) => isBelow(it) && it.getClientRects().length === 1
      && it.offsetHeight < 30 && it.getBoundingClientRect().right <= box.right),
    a: skill_a.value, b: skill_b.value, focus: document.activeElement.id, sent: window.sent ?? 0,
    open: field?.id ?? null, on: readOption(on), said: read(list?.parentNode.querySelector("[role=status]")),
    options: [...list?.querySelectorAll("[role=option]") ?? []].map(readOption),
    chosen: readOption(list?.querySelector("[aria-selected=true]")),
    inView: !on || (row.top >= box.top - 1 && row.bottom <= box.bottom + 1),
    listInView: !list || box.bottom <= innerHeight + 1,
    bold: document.querySelectorAll("[role=option] i, [role=option] small b").length,
    // The skills that fit the task come first, under a heading. A hint says when one does not.
    heads: [...list?.querySelectorAll("[role=group]") ?? []]
      .map((it) => [read(it.querySelector(".head")), it.querySelectorAll("[role=option]").length]),
    misfits: [skill_a, skill_b].map((it) => {
      const hint = document.getElementById(it.id + "-misfit");
      const isDescribed = it.getAttribute("aria-describedby")?.split(" ").includes(hint?.id);
      return { said: read(hint), sign: !!hint?.querySelector("svg"), isDescribed };
    }),
    placeholders: [skill_a.placeholder, skill_b.placeholder],
    runs: runs.value, set: read(document.querySelector(".choice:has(>.pick :checked) [data-runs]+p")),
    only: [...document.querySelectorAll(".choice:has(>.pick :checked) [name=only]:checked")]
      .map((it) => it.value),
    // The panel beside the form: what is chosen so far, and if its button can be reached.
    soFar: [...document.querySelectorAll("[data-chosen]")].filter((it) => it.offsetParent).map(read),
    canGoOn: (() => {
      const { top, bottom } = document.querySelector(".step .go").getBoundingClientRect();
      return top >= 0 && bottom <= innerHeight;
    })(),
    folds: [...document.querySelectorAll("[data-says]")].filter((it) => it.offsetParent)
      .map((it) => read(it.querySelector("summary span"))),
  };
})()`;

const [page, file] = process.argv.slice(2);
const browser = await openBrowser();
const answers = {};
for (const [name, steps] of Object.entries(JSON.parse(await readFile(file, "utf8")))) {
  answers[name] = await use(steps);
}
browser.close();
// Leaving before the last of it is written would cut it off at 64 KB.
process.stdout.write(JSON.stringify(answers), () => process.exit(0));

async function use(steps) {
  const { targetId } = await browser.send("Target.createTarget", { url: `file://${page}` });
  const { sessionId } = await browser.send("Target.attachToTarget", { targetId, flatten: true });
  const send = (method, params) => browser.send(method, params, sessionId);
  const run = async (expression) => {
    const { result, exceptionDetails } = await send("Runtime.evaluate", {
      expression, returnByValue: true,
    });
    if (exceptionDetails) throw new Error(exceptionDetails.exception.description);
    return result.value;
  };
  await send("Emulation.setDeviceMetricsOverride", {
    width: 1000, height: 700, deviceScaleFactor: 1, mobile: false,
  });
  // A new tab is "complete" too, while it is still blank.
  const isLoaded = `location.href !== "about:blank" && document.readyState === "complete"`;
  while (!await run(isLoaded)) await wait(20);
  await run(`document.forms[0].addEventListener("submit", (event) => {
    event.preventDefault(); window.sent = (window.sent ?? 0) + 1; });`);
  const seen = [];
  for (const [what, value] of steps) {
    if (what === "type") await send("Input.insertText", { text: value });
    if (what === "press") await press(send, value);
    if (what === "click") await click(send, run, value);
    await wait(30);
    seen.push(await run(SEEN));
  }
  await browser.send("Target.closeTarget", { targetId });
  return seen;
}

async function press(send, key) {
  const it = { key, code: key, windowsVirtualKeyCode: KEYS[key] };
  await send("Input.dispatchKeyEvent", { ...it, type: "keyDown", text: key === "Enter" ? "\r" : "" });
  await send("Input.dispatchKeyEvent", { ...it, type: "keyUp" });
}

// `where` is a selector, or the start of an option's text.
async function click(send, run, where) {
  const at = await run(`(() => {
    const text = ${JSON.stringify(where)};
    const option = [...document.querySelectorAll("[role=option]")]
      .find((it) => it.innerText.startsWith(text));
    const it = option ?? document.querySelector(text);
    it.scrollIntoView({ block: "nearest" });
    const { x, y, width, height } = it.getBoundingClientRect();
    return { x: x + width / 2, y: y + height / 2 };
  })()`);
  const it = { ...at, button: "left", clickCount: 1 };
  await send("Input.dispatchMouseEvent", { ...at, type: "mouseMoved" });
  await send("Input.dispatchMouseEvent", { ...it, type: "mousePressed" });
  await send("Input.dispatchMouseEvent", { ...it, type: "mouseReleased" });
}
