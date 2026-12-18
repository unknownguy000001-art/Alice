// Writes index.html with an import map and a CSP that allows exactly that inline map (by hash).
// Inline <style> and inline scripts are blocked by this CSP: put CSS and JS in files.
import { createHash } from 'node:crypto';
import { writeFileSync } from 'node:fs';
const map = JSON.stringify({ imports: {
  three: './node_modules/three/build/three.module.js',
  'three/addons/': './node_modules/three/examples/jsm/',
  '@pixiv/three-vrm': './node_modules/@pixiv/three-vrm/lib/three-vrm.module.js',
} });
const hash = createHash('sha256').update(map).digest('base64');
writeFileSync(new URL('./index.html', import.meta.url), `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'sha256-${hash}'; connect-src 'self' file: data: blob:; img-src 'self' data: blob:">
<title>alice</title>
<link rel="stylesheet" href="style.css">
<script type="importmap">${map}</script>
</head>
<body>
<canvas id="c"></canvas>
<div id="hud" hidden></div>
<script type="module" src="js/main.js"></script>
</body>
</html>
`);
console.log('index.html written, importmap hash', hash);
