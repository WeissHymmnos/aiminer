import assert from 'node:assert/strict';
import { test } from 'node:test';
import { createElement } from 'react';
import { renderToStaticMarkup } from 'react-dom/server';
import ReactMarkdown from 'react-markdown';
import { loadTypeScript } from './loadTypeScript.mjs';

const { remarkWikiLinks, transformWikiUrl } = await loadTypeScript('../src/lib/wikiLinks.ts');

function render(markdown) {
  return renderToStaticMarkup(createElement(ReactMarkdown, {
    remarkPlugins: [remarkWikiLinks],
    urlTransform: transformWikiUrl,
    children: markdown,
  }));
}

test('wiki links survive ReactMarkdown URL sanitation with their encoded target', () => {
  const html = render('Read [[因子/均线.md|moving average]].');
  assert.ok(html.includes(`href="wiki:${encodeURIComponent('因子/均线')}"`));
  assert.ok(html.includes('>moving average</a>'));
});

test('wiki URLs preserve standard unsafe-protocol protections', () => {
  for (const url of ['javascript:alert(1)', 'data:text/html,unsafe', 'wiki:%', 'wiki:']) {
    assert.equal(transformWikiUrl(url), '');
  }
  assert.equal(transformWikiUrl('https://example.test'), 'https://example.test');
});

test('wiki syntax inside existing links and code does not create nested links', () => {
  const html = render('[see [[factor]]](https://example.test) and `[[factor]]`');
  assert.equal((html.match(/<a /g) ?? []).length, 1);
  assert.ok(html.includes('>see [[factor]]</a>'));
  assert.ok(html.includes('<code>[[factor]]</code>'));
});
