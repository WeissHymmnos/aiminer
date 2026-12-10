import { loader } from '@monaco-editor/react';
// Import the editor API instead of the umbrella `monaco-editor` entry: the
// umbrella pulls every language service (TypeScript, CSS, HTML) and their
// workers, which dominated the bundle (~6.7 MB of ts.worker alone) although
// this workstation only edits python / json / markdown buffers.
import * as monaco from 'monaco-editor/esm/vs/editor/editor.api.js';
import 'monaco-editor/esm/vs/basic-languages/python/python.contribution.js';
import 'monaco-editor/esm/vs/basic-languages/markdown/markdown.contribution.js';
import 'monaco-editor/esm/vs/language/json/monaco.contribution.js';
import jsonWorker from 'monaco-editor/esm/vs/language/json/json.worker?worker';
import editorWorker from 'monaco-editor/esm/vs/editor/editor.worker?worker';

type MonacoEnvironmentWithWorkers = typeof globalThis & {
  MonacoEnvironment?: {
    getWorker: (_workerId: string, label: string) => Worker;
  };
};

const monacoGlobal = globalThis as MonacoEnvironmentWithWorkers;

monacoGlobal.MonacoEnvironment = {
  getWorker(_workerId: string, label: string) {
    if (label === 'json') {
      return new jsonWorker();
    }
    return new editorWorker();
  },
};

loader.config({ monaco });

export { monaco };
