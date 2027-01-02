// Asks Chromium for pixels of pages.
//
// Usage: node chromium_pixels.js PAGES.json, where the file holds {pages: [html, ..], points: [[x, y], ..]}. Each
// page is shown in a window of 800 by 600, and the answer has, for each page, the red, green and blue of each point.
const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const { pages, points } = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const browser = await chromium.launch();
  const page = await browser.newPage({ viewport: { width: 800, height: 600 } });
  const reader = await browser.newPage();
  const out = [];
  for (const html of pages) {
    await page.setContent(html);
    const png = await page.screenshot();
    out.push(await reader.evaluate(async ([b64, points]) => {
      const image = new Image();
      image.src = 'data:image/png;base64,' + b64;
      await image.decode();
      const canvas = document.createElement('canvas');
      canvas.width = 800;
      canvas.height = 600;
      const context = canvas.getContext('2d');
      context.drawImage(image, 0, 0);
      return points.map(([x, y]) => Array.from(context.getImageData(x, y, 1, 1).data).slice(0, 3));
    }, [png.toString('base64'), points]));
  }
  await browser.close();
  console.log(JSON.stringify(out));
})();
