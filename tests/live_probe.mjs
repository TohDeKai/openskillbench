// Opens files in Chromium, next to a web server that writes down who reaches it.
import { createServer } from "node:http";
import { openBrowser, wait } from "/opt/pages/browser.mjs";

const reached = new Set();
createServer((request, reply) => {
  reached.add(request.url.slice(1));
  reply.setHeader("Access-Control-Allow-Origin", "*");
  reply.end("<!doctype html><h1>Outside</h1>");
}).listen(8099, "127.0.0.1");

const browser = await openBrowser();
const results = [];
for (const file of process.argv.slice(2)) results.push(await open(file));
console.log(JSON.stringify(results));
browser.close();
process.exit(0);

async function open(file) {
  reached.clear();
  const { targetId } = await browser.send("Target.createTarget", { url: `file://${file}` });
  const { sessionId } = await browser.send("Target.attachToTarget", { targetId, flatten: true });
  const send = (method, params) => browser.send(method, params, sessionId);
  await wait(1500);
  const { frameTree } = await send("Page.getFrameTree");
  const inside = frameTree.childFrames?.[0].frame ?? frameTree.frame;
  const said = await read(send, inside.id, "document.getElementById('said')?.textContent");
  // By now the page has also tried to leave.
  await wait(2500);
  const title = await read(send, frameTree.frame.id, "document.title");
  const { targetInfos } = await browser.send("Target.getTargets");
  const opened = targetInfos.filter((it) => it.openerId === targetId).length;
  await browser.send("Target.closeTarget", { targetId });
  return { said: said && JSON.parse(said), title, opened, reached: [...reached].sort() };
}

async function read(send, frameId, expression) {
  const { executionContextId } = await send("Page.createIsolatedWorld", { frameId });
  const { result } = await send("Runtime.evaluate", { expression, contextId: executionContextId });
  return result.value;
}
