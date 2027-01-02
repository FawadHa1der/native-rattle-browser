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
          boxes[element.getAttribute('data-n')] = [...element.getClientRects()].map(r => [r.x, r.y, r.width, r.height]);
        }
      }
      return boxes;
    }));
  }
  await browser.close();
  console.log(JSON.stringify(out));
})();
