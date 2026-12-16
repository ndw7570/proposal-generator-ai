import { mkdirSync, readFileSync, readdirSync, writeFileSync } from 'node:fs';
import { dirname, join, resolve } from 'node:path';

const [, , distArg, outArg] = process.argv;
if (!distArg || !outArg) {
  console.error('사용법: node scripts/inline-mockup.mjs <빌드 폴더> <출력 html>');
  process.exit(1);
}

const dist = resolve(distArg);
const out = resolve(outArg);
let html = readFileSync(join(dist, 'index.html'), 'utf8');

const assets = readdirSync(join(dist, 'assets'));
const js = assets.filter((f) => f.endsWith('.js'));
const css = assets.filter((f) => f.endsWith('.css'));
if (js.length !== 1 || css.length !== 1) {
  console.error(`JS·CSS 가 하나씩이어야 한다. JS ${js.length}개, CSS ${css.length}개: ${assets.join(', ')}`);
  process.exit(1);
}

const escapeScript = (code) => code.replace(/<\/script/gi, '<\\/script');
const modeInit = readFileSync(join(dist, 'ix-mode-init.js'), 'utf8');
const script = readFileSync(join(dist, 'assets', js[0]), 'utf8');
const style = readFileSync(join(dist, 'assets', css[0]), 'utf8');

const replaceOnce = (pattern, replacement, label) => {
  if (!pattern.test(html)) {
    console.error(`index.html 에서 ${label} 자리를 찾지 못했다`);
    process.exit(1);
  }
  html = html.replace(pattern, () => replacement);
};

replaceOnce(/<script src="\.\/ix-mode-init\.js"><\/script>/, `<script>${escapeScript(modeInit)}</script>`, 'ix-mode-init');
replaceOnce(/<script type="module" crossorigin src="[^"]+"><\/script>/, '', '모듈 스크립트');
replaceOnce(/<link rel="stylesheet" crossorigin href="[^"]+">/, `<style>${style}</style>`, '스타일');
replaceOnce(/<\/body>/, `<script type="module">${escapeScript(script)}</script></body>`, '본문 끝');

mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, html);
console.log(`목업 HTML: ${out} (${(html.length / 1024 / 1024).toFixed(1)}MB)`);
