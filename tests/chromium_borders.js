// Asks Chromium for the computed borders of a page's elements.
//
// Usage: node chromium_borders.js CASES.json, where the file holds a list of pages as HTML. It prints a list with, for
// each page, {n: [widths, styles, colors, background]} for every element with a `data-n`: the computed
// `border-top-width` and so on for the top, right, bottom and left sides, and `background-color`, as CSS text.
const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const pages = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const browser = await chromium.launch({ args: ['--blink-settings=minimumLogicalFontSize=0'] });
  const page = await browser.newPage({ viewport: { width: 800, height: 600 } });
  const out = [];
  for (const html of pages) {
    await page.setContent(html);
    out.push(await page.evaluate(() => {
      const found = {};
      for (const element of document.querySelectorAll('[data-n]')) {
        const style = getComputedStyle(element);
        const sides = ['top', 'right', 'bottom', 'left'];
        found[element.getAttribute('data-n')] = ['width', 'style', 'color'].map(
          (what) => sides.map((side) => style.getPropertyValue(`border-${side}-${what}`))).concat([style.backgroundColor]);
      }
      return found;
    }));
  }
  await browser.close();
  console.log(JSON.stringify(out));
})();
