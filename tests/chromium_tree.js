// Asks Chromium for the trees of a list of documents.
//
// Usage: node chromium_tree.js DOCUMENTS.json, where the file holds a list of texts. It prints, for each, the tree
// that Chromium's parser builds with scripting off, as nested lists: a string for text, {comment} for a comment,
// {doctype} for a DOCTYPE, and [name, attributes, children] for an element.
const { chromium } = require('playwright');
const fs = require('fs');

(async () => {
  const texts = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
  const browser = await chromium.launch();
  const page = await browser.newPage();
  await page.setContent('<!DOCTYPE html>');
  const out = await page.evaluate((texts) => texts.map((text) => {
    const walk = (node) => {
      const out = [];
      for (const child of node.childNodes) {
        if (child.nodeType === Node.TEXT_NODE) {
          if (out.length && typeof out[out.length - 1] === 'string') out[out.length - 1] += child.data;
          else out.push(child.data);
        } else if (child.nodeType === Node.COMMENT_NODE) {
          out.push({ comment: child.data });
        } else if (child.nodeType === Node.DOCUMENT_TYPE_NODE) {
          out.push({ doctype: child.name });
        } else if (child.nodeType === Node.ELEMENT_NODE) {
          const attributes = {};
          for (const attribute of child.attributes) attributes[attribute.name] = attribute.value;
          out.push([child.localName, attributes, walk(child)]);
        }
      }
      return out;
    };
    return walk(new DOMParser().parseFromString(text, 'text/html'));
  }), texts);
  await browser.close();
  console.log(JSON.stringify(out));
})();
