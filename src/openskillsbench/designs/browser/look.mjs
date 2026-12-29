// Opens a finished page on a laptop and on a phone, checks it, and takes the pictures to judge.
import { access, constants, readFile } from "node:fs/promises";
import { openBrowser } from "/opt/pages/browser.mjs";

const LAPTOP = { width: 1280, height: 800 };
const PHONE = { width: 375, height: 812 };
const TALLEST = 7000;
const SMALL = 0.375;

const page = process.argv[2];
const axe = await readFile("/opt/look/node_modules/axe-core/axe.min.js", "utf8");
await access(page, constants.R_OK);
const browser = await openBrowser();
// What goes wrong before this line is not the page's fault.
console.log("ready");
try {
  const laptop = await browser.open(page, LAPTOP.width, LAPTOP.height);
  const faint = await laptop.run(faintWords, axe);
  const pictures = {
    laptop: await whole(laptop),
    small: await laptop.picture({ ...LAPTOP, scale: SMALL, format: "webp", quality: 80 }),
  };
  const phone = await browser.open(page, PHONE.width, PHONE.height, { mobile: true });
  pictures.phone = await whole(phone);
  console.log(JSON.stringify({
    faint,
    sideways: (await phone.run(widthNeeded)) > PHONE.width + 1,
    errors: Math.max(laptop.errors, phone.errors),
    outside: new Set([...laptop.outside, ...phone.outside]).size,
    pictures,
  }));
} finally {
  browser.close();
}

async function whole(page) {
  const height = Math.min(await page.run(() => document.documentElement.scrollHeight), TALLEST);
  return page.picture({ height, format: "webp", quality: 82 });
}

function widthNeeded() {
  return document.documentElement.scrollWidth;
}

// Counts the parts with too little contrast to read easily, by the WCAG AA rule.
async function faintWords(source) {
  (0, eval)(source);
  const { violations } = await globalThis.axe.run(document, {
    runOnly: ["color-contrast"], resultTypes: ["violations"],
  });
  return violations.reduce((sum, violation) => sum + violation.nodes.length, 0);
}
