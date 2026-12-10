import type { WikiGraphEdge, WikiGraphNode } from '../types';

type WikiGraph = { nodes: WikiGraphNode[]; edges: WikiGraphEdge[] };

export function getWikiGraphData(graph: WikiGraph | undefined, slug?: string) {
  // The renderer mutates these objects; never hand it the query cache itself.
  const nodes = (graph?.nodes ?? []).map((node) => ({ ...node }));
  const links = (graph?.edges ?? []).map((edge) => ({
    ...edge,
    source: typeof edge.source === 'string' ? edge.source : edge.source.id,
    target: typeof edge.target === 'string' ? edge.target : edge.target.id,
  }));
  if (!slug) return { nodes, links };

  const selected = new Set(nodes.filter((node) => node.slug === slug).map((node) => node.id));
  const allowed = new Set(selected);
  for (const link of links) {
    if (selected.has(link.source)) allowed.add(link.target);
    if (selected.has(link.target)) allowed.add(link.source);
  }
  return {
    nodes: nodes.filter((node) => allowed.has(node.id)),
    links: links.filter((link) => allowed.has(link.source) && allowed.has(link.target)),
  };
}

export function getWikiGraphLabel(node: Pick<WikiGraphNode, 'title' | 'type' | 'status'>) {
  // ForceGraph inserts tooltip strings as HTML, unlike React text children.
  const entities: Record<string, string> = {
    '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;',
  };
  return [node.title, node.type, node.status]
    .map((value) => String(value).replace(/[&<>"']/g, (character) => entities[character]))
    .join('<br>');
}
