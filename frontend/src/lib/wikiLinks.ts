import { defaultUrlTransform } from 'react-markdown';

export function transformWikiUrl(url: string) {
  if (url.startsWith('wiki:')) {
    try {
      return decodeURIComponent(url.slice(5)).trim() ? url : '';
    } catch {
      return '';
    }
  }
  return defaultUrlTransform(url);
}

type MarkdownNode = {
  type: string;
  value?: string;
  url?: string;
  title?: string | null;
  children?: MarkdownNode[];
};

function normalizeWikiLinkTarget(value: string) {
  return value.trim().replace(/\.md$/i, '').replace(/^\/+/, '');
}

function splitWikiLinks(value: string) {
  const nodes: MarkdownNode[] = [];
  const regex = /\[\[([^\]\n]+)\]\]/g;
  let lastIndex = 0;
  let match: RegExpExecArray | null;

  while ((match = regex.exec(value))) {
    const [raw, inner] = match;
    const [targetText, labelText] = inner.split('|');
    const target = normalizeWikiLinkTarget(targetText ?? '');
    if (!target) {
      continue;
    }
    if (match.index > lastIndex) {
      nodes.push({ type: 'text', value: value.slice(lastIndex, match.index) });
    }
    nodes.push({
      type: 'link',
      url: `wiki:${encodeURIComponent(target)}`,
      title: null,
      children: [
        { type: 'text', value: (labelText ?? target).trim() || target },
      ],
    });
    lastIndex = match.index + raw.length;
  }

  if (!nodes.length) {
    return null;
  }
  if (lastIndex < value.length) {
    nodes.push({ type: 'text', value: value.slice(lastIndex) });
  }
  return nodes;
}

function transformWikiLinks(node: MarkdownNode) {
  if (!node.children?.length || ['link', 'linkReference'].includes(node.type)) {
    return;
  }
  const nextChildren: MarkdownNode[] = [];
  for (const child of node.children) {
    if (child.type === 'text' && typeof child.value === 'string') {
      nextChildren.push(...(splitWikiLinks(child.value) ?? [child]));
      continue;
    }
    transformWikiLinks(child);
    nextChildren.push(child);
  }
  node.children = nextChildren;
}

export function remarkWikiLinks() {
  return (tree: MarkdownNode) => transformWikiLinks(tree);
}

