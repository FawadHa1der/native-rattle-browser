// Asks Chromium what colors a list of values are.
//
// Usage: node chromium_colors.js VALUES.json, where the file holds a list of values for `color`. It prints a list
// with, for each value, the computed color as CSS text, `currentcolor` for that keyword, or null when Chromium
// doesn't take the value.
const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const values = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.setContent('<!DOCTYPE html><div id="a"></div>');
  const out = await page.evaluate((values) => values.map((value) => {
    const element = document.getElementById('a');
    element.style.color = '';
    element.style.color = value;
    if (!element.style.color) return null;
    if (element.style.color.toLowerCase() === 'currentcolor') return 'currentcolor';
    return getComputedStyle(element).color;
  }), values);
  await browser.close();
  console.log(JSON.stringify(out));
})();
