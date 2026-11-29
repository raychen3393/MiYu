// 打包萌宠小农场 3D 画面：src/embed.js（含 Three.js r170）→ assets/farm3d/farm3d.bundle.js
// 用法（需要 Node 18+，首次需联网装依赖）：
//   cd web/farm3d && npm install && npm run build
// 产物是单个离线脚本，不依赖任何网络资源；PyInstaller 打包时随 assets 一起进 exe。
import { build } from 'esbuild';
import { copyFileSync, mkdirSync, statSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const outDir = resolve(here, '../../assets/farm3d');
mkdirSync(outDir, { recursive: true });

await build({
  entryPoints: [resolve(here, 'src/embed.js')],
  bundle: true,
  format: 'iife',
  minify: true,
  target: ['chrome108'],          // Qt 6.5 WebEngine 基于 Chromium 108
  legalComments: 'eof',
  outfile: resolve(outDir, 'farm3d.bundle.js'),
  logLevel: 'info',
});
copyFileSync(resolve(here, 'node_modules/three/LICENSE'), resolve(outDir, 'THREE-LICENSE.txt'));
const kb = (statSync(resolve(outDir, 'farm3d.bundle.js')).size / 1024).toFixed(0);
console.log(`farm3d.bundle.js 已生成（${kb} KB）`);
