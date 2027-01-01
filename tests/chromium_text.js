// Lays pages out in Chromium and prints where each block and each character is.
//
// Usage: node chromium_text.js CASES.json, where the file holds a list of pages as HTML. It prints a list with, for
// each page, `boxes`, of the elements that have a `data-n` and a box that is a block, as {n: [x, y, width, height]},
// and `places`, of each character that isn't a space and that has a box, in the document's order, as [character, x, y].
const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const pages = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  // Chromium has a setting that raises a small font size to 6px, which isn't CSS: it is turned off.
  const browser = await chromium.launch({ args: ['--blink-settings=minimumLogicalFontSize=0'] });
  const page = await browser.newPage({ viewport: { width: 800, height: 600 } });
  const out = [];
  for (const html of pages) {
    await page.setContent(html);
    await page.evaluate(() => document.fonts.load('16px Measure').then(() => document.fonts.ready));
    out.push(await page.evaluate(() => {
      const boxes = {};
      for (const element of document.querySelectorAll('[data-n]')) {
        if (element.getClientRects().length && getComputedStyle(element).display === 'block') {
          const box = element.getBoundingClientRect();
          boxes[element.getAttribute('data-n')] = [box.x, box.y, box.width, box.height];
        }
      }
      const places = [];
      const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT);
      const range = document.createRange();
      for (let node = walker.nextNode(); node; node = walker.nextNode()) {
        for (let index = 0; index < node.data.length; index++) {
          if (/\s/.test(node.data[index])) continue;
          range.setStart(node, index);
          range.setEnd(node, index + 1);
          const rects = range.getClientRects();
          if (rects.length) places.push([node.data[index], rects[0].x, rects[0].y]);
        }
      }
      return { boxes, places };
    }));
  }
  await browser.close();
  console.log(JSON.stringify(out));
})();
