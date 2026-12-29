// Opens pages in Chromium through its DevTools protocol, so that no package is needed.
import { spawn } from "node:child_process";
import { mkdtemp } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join, resolve } from "node:path";
import { createInterface } from "node:readline";
import { pathToFileURL } from "node:url";

const SECONDS_TO_LOAD = 15;
const SCROLL_STEP = 600;

export const wait = (ms) => new Promise((done) => setTimeout(done, ms));

export async function openBrowser() {
  const profile = await mkdtemp(join(tmpdir(), "browser-"));
  const process = spawn(
    "chromium",
    ["--headless=new", "--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu",
      "--hide-scrollbars", "--remote-debugging-port=0", `--user-data-dir=${profile}`, "about:blank"],
    { stdio: ["ignore", "ignore", "pipe"] },
  );
  const socket = new WebSocket(await address(process));
  await new Promise((done, fail) => {
    socket.onopen = done;
    socket.onerror = () => fail(new Error("The browser did not answer."));
  });
  return new Browser(process, socket);
}

async function address(process) {
  for await (const line of createInterface({ input: process.stderr })) {
    const found = line.match(/^DevTools listening on (ws:\S+)/);
    if (found) return found[1];
  }
  throw new Error("The browser did not start.");
}

class Browser {
  #waiting = new Map();
  #listeners = new Set();
  #sent = 0;

  constructor(process, socket) {
    this.process = process;
    this.socket = socket;
    socket.onmessage = ({ data }) => this.#receive(JSON.parse(data));
  }

  #receive(message) {
    if (!message.id) return this.#listeners.forEach((listener) => listener(message));
    const { done, fail } = this.#waiting.get(message.id);
    this.#waiting.delete(message.id);
    if (message.error) fail(new Error(message.error.message));
    else done(message.result);
  }

  send(method, params = {}, sessionId = undefined) {
    const id = ++this.#sent;
    this.socket.send(JSON.stringify({ id, method, params, sessionId }));
    return new Promise((done, fail) => this.#waiting.set(id, { done, fail }));
  }

  // The page is shown as it is for someone who asked for less motion.
  async open(file, width, height, { mobile = false } = {}) {
    const { targetId } = await this.send("Target.createTarget", { url: "about:blank" });
    const { sessionId } = await this.send("Target.attachToTarget", { targetId, flatten: true });
    const page = new Page(this, sessionId, width);
    this.#listeners.add((message) => message.sessionId === sessionId && page.heard(message));
    for (const part of ["Page", "Runtime", "Network"]) await page.send(`${part}.enable`);
    await page.send("Network.setBlockedURLs", { urls: ["http://*", "https://*"] });
    await page.send("Emulation.setDeviceMetricsOverride",
      { width, height, deviceScaleFactor: 1, mobile });
    await page.send("Emulation.setEmulatedMedia",
      { features: [{ name: "prefers-reduced-motion", value: "reduce" }] });
    if (file) await page.load(pathToFileURL(resolve(file)).href);
    return page;
  }

  close() {
    this.socket.close();
    this.process.kill("SIGKILL");
  }
}

class Page {
  errors = 0;
  outside = new Set();
  #loaded;
  #world;

  constructor(browser, sessionId, width) {
    this.browser = browser;
    this.sessionId = sessionId;
    this.width = width;
    this.loading = new Promise((done) => { this.#loaded = done; });
  }

  send(method, params) {
    return this.browser.send(method, params, this.sessionId);
  }

  heard({ method, params }) {
    if (method === "Page.loadEventFired") this.#loaded();
    if (method === "Runtime.exceptionThrown") this.errors += 1;
    if (method === "Page.javascriptDialogOpening") {
      this.send("Page.handleJavaScriptDialog", { accept: true }).catch(() => {});
    }
    if (method === "Network.requestWillBeSent" && /^https?:/.test(params.request.url)) {
      this.outside.add(params.request.url);
    }
  }

  async load(url) {
    const { errorText } = await this.send("Page.navigate", { url });
    if (errorText) throw new Error(`The page cannot be opened: ${errorText}`);
    // A timer that is left running would keep the whole program waiting for it.
    let limit;
    const late = new Promise((done) => { limit = setTimeout(done, SECONDS_TO_LOAD * 1000); });
    await Promise.race([this.loading, late]);
    clearTimeout(limit);
    await this.run(scrollThrough, SCROLL_STEP);
    await wait(400);
  }

  // A world of its own, so that nothing in the page can change what is measured.
  async run(work, ...given) {
    if (!this.#world) {
      const { frameTree } = await this.send("Page.getFrameTree");
      const world = await this.send("Page.createIsolatedWorld", { frameId: frameTree.frame.id });
      this.#world = world.executionContextId;
    }
    const { result, exceptionDetails } = await this.send("Runtime.evaluate", {
      expression: `(${work})(...${JSON.stringify(given)})`,
      contextId: this.#world, awaitPromise: true, returnByValue: true,
    });
    if (exceptionDetails) throw new Error(exceptionDetails.exception?.description ?? "It failed.");
    return result.value;
  }

  async picture({ top = 0, height, scale = 1, format = "png", quality = undefined }) {
    const clip = { x: 0, y: top, width: this.width, height, scale };
    const { data } = await this.send("Page.captureScreenshot",
      { format, quality, clip, captureBeyondViewport: true });
    return data;
  }
}

// Many pages show their parts only once they have been scrolled to.
async function scrollThrough(step) {
  const pause = () => new Promise((done) => setTimeout(done, 40));
  const height = () => Math.min(document.documentElement.scrollHeight, 20000);
  for (let y = 0; y < height(); y += step) {
    scrollTo({ top: y, behavior: "instant" });
    await pause();
  }
  scrollTo({ top: 0, behavior: "instant" });
}
