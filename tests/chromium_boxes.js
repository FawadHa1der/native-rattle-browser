// Lays pages out in Chromium and prints each block's border box.
//
// Usage: node chromium_boxes.js CASES.json, where the file holds a list of pages as HTML. It prints a list with, for
// each page, the boxes of the elements that have a `data-n` and a box that is a block: {n: [x, y, width, height]}.
const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const pages = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 800, height: 600 } });
  const out = [];
  for (const html of pages) {
    await page.setContent(html);
    out.push(await page.evaluate(() => {
      const found = {};
      for (const element of document.querySelectorAll('[data-n]')) {
        const display = getComputedStyle(element).display;
        if (element.getClientRects().length && ['block', 'flow-root', 'list-item'].includes(display)) {
          const box = element.getBoundingClientRect();
          found[element.getAttribute('data-n')] = [box.x, box.y, box.width, box.height];
        }
      }
      return found;
    }));
  }
  await browser.close();
  console.log(JSON.stringify(out));
})();
