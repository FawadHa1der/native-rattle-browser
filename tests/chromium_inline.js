const { chromium } = require('playwright');
const fs = require('fs');
(async () => {
  const pages = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const browser = await chromium.launch({ args: ['--blink-settings=minimumLogicalFontSize=0'] });
  const page = await browser.newPage({ viewport: { width: 800, height: 600 } });
  const out = [];
  for (const html of pages) {
    await page.setContent(html);
    await page.evaluate(() => document.fonts.load('16px Measure').then(() => document.fonts.ready));
    out.push(await page.evaluate(() => {
      const boxes = {};
      for (const element of document.querySelectorAll('[data-n]')) {
        if (getComputedStyle(element).display === 'inline' && element.tagName !== 'BR') {
          const inside = [...element.querySelectorAll('*')].filter(e => getComputedStyle(e).display === 'block').map(e => e.getBoundingClientRect());
          // The part of an inline element around a block inside it is in this list, but Chromium paints nothing for it.
          boxes[element.getAttribute('data-n')] = [...element.getClientRects()].filter(r => r.height > 0 && !(inside.some(b => b.top === r.top) && inside.some(b => b.bottom === r.bottom))).map(r => [r.x, r.y, r.width, r.height]);
        }
      }
      return boxes;
    }));
  }
  await browser.close();
  console.log(JSON.stringify(out));
})();
