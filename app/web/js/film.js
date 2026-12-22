// test:film (tests and films only): a picture of her every 1/fps s with where she is, what she says and does, for a film made
// without the screen (tools that put them on a made-up desktop). The host keeps them only in a test's own folder (ALICE_PICTURES).
export function film({ secs, fps, canvas, send, where }) {
  const c = document.createElement('canvas'), g = c.getContext('2d'); let t0 = 0, n = 0;
  return (now, x, y, w, h) => {
    t0 ||= now;
    const t = (now - t0) / 1000;
    if (t > secs || t < n / fps) return;
    n = Math.floor(t * fps) + 1;
    c.width = canvas.width; c.height = canvas.height; g.drawImage(canvas, 0, 0);
    send('picture', { data: c.toDataURL('image/png'), film: { t: +t.toFixed(3), x, y, w, h, ...where() } });
  };
}
