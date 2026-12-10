import { lazy, Suspense, useEffect, useRef, useState } from 'react';

type Props = {
  value: string;
  onChange: (value: string) => void;
  language?: 'python' | 'json' | 'markdown' | 'plaintext';
  height?: number | string;
  minimap?: boolean;
  readOnly?: boolean;
};

// Monaco plus its worker is ~3.6 MB, so it is split into its own chunk, and the
// chunk is only fetched once the editor is actually about to be shown: the
// placeholder mounts the real editor when it scrolls into view (or immediately
// on click/focus). Pages that never open the editor never download it.
const CodeEditorImpl = lazy(() =>
  import('./CodeEditor').then((module) => ({ default: module.CodeEditor })),
);

/**
 * Resolve the element that actually scrolls in this app.
 *
 * The workstation renders inside resizable panels with their own scroll
 * containers, so `viewport` alone would leave off-screen editors permanently
 * unloaded when the panel is scrolled instead of the window.
 */
function rootMarginFor(el: HTMLElement | null): Element | null {
  let node = el?.parentElement ?? null;
  while (node) {
    const style = window.getComputedStyle(node);
    const scrollable = /(auto|scroll)/.test(style.overflowY);
    if (scrollable && node.scrollHeight > node.clientHeight) {
      return node;
    }
    node = node.parentElement;
  }
  return null;
}

export function CodeEditorLazy(props: Props) {
  const height = props.height ?? 240;
  const holderRef = useRef<HTMLDivElement | null>(null);
  const [visible, setVisible] = useState(false);

  useEffect(() => {
    if (visible) return;
    const el = holderRef.current;
    if (!el) return;
    if (typeof IntersectionObserver === 'undefined') {
      setVisible(true);
      return;
    }
    const observer = new IntersectionObserver(
      (entries) => {
        if (entries.some((entry) => entry.isIntersecting)) {
          setVisible(true);
          observer.disconnect();
        }
      },
      { root: rootMarginFor(el), rootMargin: '200px 0px' },
    );
    observer.observe(el);
    return () => observer.disconnect();
  }, [visible]);

  if (!visible) {
    return (
      <div
        ref={holderRef}
        className="status-block loading"
        style={{
          height,
          display: 'flex',
          alignItems: 'center',
          justifyContent: 'center',
          cursor: 'pointer',
        }}
        role="button"
        tabIndex={0}
        onClick={() => setVisible(true)}
        onKeyDown={(event) => {
          if (event.key === 'Enter' || event.key === ' ') {
            setVisible(true);
          }
        }}
      >
        Loading editor… (click to load now)
      </div>
    );
  }

  return (
    <Suspense
      fallback={
        <div
          className="status-block loading"
          style={{ height, display: 'flex', alignItems: 'center' }}
        >
          Loading editor…
        </div>
      }
    >
      <CodeEditorImpl {...props} />
    </Suspense>
  );
}
