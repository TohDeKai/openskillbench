#!/usr/bin/env node
import { writeFile } from "node:fs/promises";
import { openBrowser } from "./browser.mjs";

const USAGE = `Takes a picture of a web page.

  screenshot PAGE PICTURE [WIDTHxHEIGHT] [FROM_TOP]

  screenshot index.html laptop.png                   what a laptop shows first, 1280x800
  screenshot index.html lower.png 1280x800 800       the same, 800 pixels further down
  screenshot index.html phone.png 375x812            what a phone shows first
`;

const [page, picture, size = "1280x800", top = "0"] = process.argv.slice(2);
const [, width, height] = size.match(/^(\d{2,4})x(\d{2,4})$/) ?? [];
if (!page || !picture || !width || !/^\d+$/.test(top)) {
  console.error(USAGE);
  process.exit(2);
}
let browser;
try {
  browser = await openBrowser();
  const opened = await browser.open(page, +width, +height, { mobile: +width < 768 });
  await writeFile(picture, await opened.picture({ top: +top, height: +height }), "base64");
  const total = await opened.run(() => document.documentElement.scrollHeight);
  console.log(`Saved ${picture}. The page is ${total} pixels high.`);
} catch (error) {
  console.error(error.message);
  process.exitCode = 1;
} finally {
  browser?.close();
}
