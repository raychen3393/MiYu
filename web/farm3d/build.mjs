// 打包 3D 离线前端脚本（含 Three.js r170）：
//   1) 萌宠小农场：src/embed.js       → assets/farm3d/farm3d.bundle.js
//   2) 萌宠骗子酒馆：src/liar3d/embed.js → assets/liar3d/liar3d.bundle.js
//   3) 萌宠花园岛：src/garden3d/embed.js → assets/garden3d/garden3d.bundle.js（4.8.0）
// 用法（需要 Node 18+，首次需联网装依赖）：
//   cd web/farm3d && npm install && npm run build
// 产物均为单个离线脚本，不依赖任何网络资源；PyInstaller 打包时随 assets 一起进 exe。
import { build } from 'esbuild';
import { copyFileSync, mkdirSync, statSync } from 'node:fs';
import { dirname, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const here = dirname(fileURLToPath(import.meta.url));
const targets = [
  { entry: 'src/embed.js', outDir: '../../assets/farm3d', outFile: 'farm3d.bundle.js' },
  { entry: 'src/liar3d/embed.js', outDir: '../../assets/liar3d', outFile: 'liar3d.bundle.js' },
  { entry: 'src/garden3d/embed.js', outDir: '../../assets/garden3d', outFile: 'garden3d.bundle.js' },
];

for (const t of targets) {
  const dir = resolve(here, t.outDir);
  mkdirSync(dir, { recursive: true });
  const outfile = resolve(dir, t.outFile);
  await build({
    entryPoints: [resolve(here, t.entry)],
    bundle: true,
    format: 'iife',
    minify: true,
    target: ['chrome108'],          // Qt 6.5 WebEngine 基于 Chromium 108
    legalComments: 'eof',
    outfile,
    logLevel: 'info',
  });
  copyFileSync(resolve(here, 'node_modules/three/LICENSE'), resolve(dir, 'THREE-LICENSE.txt'));
  const kb = (statSync(outfile).size / 1024).toFixed(0);
  console.log(`${t.outFile} 已生成（${kb} KB）`);
}
