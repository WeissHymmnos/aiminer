import assert from 'node:assert/strict';
import { test } from 'node:test';
import { loadTypeScript } from './loadTypeScript.mjs';

const { getWikiGraphData, getWikiGraphLabel } = await loadTypeScript('../src/lib/wikiGraph.ts');

test('graph simulation cannot mutate the API cache or retain stale endpoint objects', () => {
  const a = { id: 'a', slug: 'page-a', title: 'A' };
  const b = { id: 'b', slug: 'page-b', title: 'B' };
  const graph = { nodes: [a, b], edges: [{ source: a, target: b, kind: 'wikilink' }] };
  const rendered = getWikiGraphData(graph);
  assert.equal(rendered.links[0].source, 'a');
  rendered.nodes[0].x = 12;
  rendered.links[0].source = rendered.nodes[0];
  assert.equal(a.x, undefined);
  assert.equal(graph.edges[0].source, a);
  assert.equal(getWikiGraphData(graph).links[0].source, 'a');
});

test('local graphs include incoming and outgoing neighbors without dangling edges', () => {
  const graph = {
    nodes: ['a', 'b', 'c', 'd'].map((id) => ({ id, slug: `page-${id}` })),
    edges: [
      { source: 'a', target: 'b' },
      { source: 'c', target: 'a' },
      { source: 'c', target: 'd' },
    ],
  };
  const local = getWikiGraphData(graph, 'page-a');
  assert.deepEqual(local.nodes.map((node) => node.id), ['a', 'b', 'c']);
  assert.equal(local.links.length, 2);
});

test('wiki metadata cannot inject HTML into ForceGraph tooltips', () => {
  const label = getWikiGraphLabel({
    title: '<img src=x onerror="alert(1)"> & factor',
    type: 'factor_card',
    status: '<script>unsafe</script>',
  });
  assert.ok(!label.includes('<img'));
  assert.ok(!label.includes('<script>'));
  assert.ok(label.includes('&lt;img src=x onerror=&quot;alert(1)&quot;&gt; &amp; factor'));
  assert.ok(label.includes('<br>factor_card<br>'));
});
