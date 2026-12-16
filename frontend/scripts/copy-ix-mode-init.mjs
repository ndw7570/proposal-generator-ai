import { copyFileSync, existsSync } from 'node:fs';
import { fileURLToPath } from 'node:url';

const source = fileURLToPath(new URL('../node_modules/@interx/react-components/dist/ix-mode-init.js', import.meta.url));
const target = fileURLToPath(new URL('../public/ix-mode-init.js', import.meta.url));

if (!existsSync(source)) {
  console.error(`ix-mode-init.js 를 찾지 못했다: ${source}\nnpm install 을 먼저 실행한다.`);
  process.exit(1);
}
copyFileSync(source, target);
