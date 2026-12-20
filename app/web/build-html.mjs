// Writes index.html (the overlay) and sheet.html (the clip contact-sheet tool) with an import map and
// a CSP that allows exactly that inline map (by hash).
// Inline <style> and inline scripts are blocked by this CSP: put CSS and JS in files.
import { createHash } from 'node:crypto';
import { writeFileSync } from 'node:fs';
const map = JSON.stringify({ imports: {
  three: './node_modules/three/build/three.module.js',
  'three/addons/': './node_modules/three/examples/jsm/',
  '@pixiv/three-vrm': './node_modules/@pixiv/three-vrm/lib/three-vrm.module.js',
  '@pixiv/three-vrm-animation': './node_modules/@pixiv/three-vrm-animation/lib/three-vrm-animation.module.js',
} });
const hash = createHash('sha256').update(map).digest('base64');
const page = (title, body, css = '') => `<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'self'; script-src 'self' 'sha256-${hash}'; connect-src 'self' file: data: blob:; img-src 'self' data: blob:">
<title>${title}</title>
<link rel="stylesheet" href="style.css">${css}
<script type="importmap">${map}</script>
</head>
<body>
${body}
</body>
</html>
`;
writeFileSync(new URL('./index.html', import.meta.url), page('alice', `<canvas id="c"></canvas>
<div id="bubble" hidden></div>
<div id="hud" hidden></div>
<script type="module" src="js/main.js"></script>`, '\n<link rel="stylesheet" href="panel.css">'));
writeFileSync(new URL('./sheet.html', import.meta.url), page('alice clip sheet', `<canvas id="c"></canvas>
<script type="module" src="js/sheet.js"></script>`));
console.log('index.html + sheet.html written, importmap hash', hash);
