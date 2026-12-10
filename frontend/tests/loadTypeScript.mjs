import { readFile } from 'node:fs/promises';
import ts from 'typescript';

// Exercise the actual browser modules with the existing TypeScript compiler.
// Native Node tests need concrete module URLs and Vite's environment replaced.
export async function loadTypeScript(path, env = {}) {
  const url = new URL(path, import.meta.url);
  const source = await readFile(url, 'utf8');
  const { outputText } = ts.transpileModule(source, {
    compilerOptions: {
      target: ts.ScriptTarget.ES2020,
      module: ts.ModuleKind.ESNext,
    },
  });
  const javascript = outputText
    .replaceAll('import.meta.env', `(${JSON.stringify(env)})`)
    .replace(/from (['"])([^'"]+)\1/g, (_match, quote, specifier) => {
      const target = specifier.startsWith('.')
        ? new URL(specifier, url).href
        : import.meta.resolve(specifier);
      return `from ${quote}${target}${quote}`;
    });
  return import(`data:text/javascript;base64,${Buffer.from(javascript).toString('base64')}`);
}
