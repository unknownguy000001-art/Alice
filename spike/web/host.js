// Host bridge: Electron exposes window.spike via its preload; WebKitGTK gets config from the
// URL and talks back through a script-message handler named "spike".
window.spikeHost = window.spike ? {
  config: () => window.spike.config(),
  modelBytes: () => window.spike.modelBytes(),
  bodyRect: (r) => window.spike.bodyRect(r),
  stats: (s) => window.spike.stats(s),
  event: (e) => window.spike.event(e),
} : (() => {
  const q = new URLSearchParams(location.search);
  const post = (type, data) => window.webkit?.messageHandlers?.spike?.postMessage(JSON.stringify({ type, ...data }));
  return {
    config: async () => ({ fps: Number(q.get('fps') ?? 60), still: q.get('still') === '1', heightPx: Number(q.get('h') || 300),
      surface: q.get('surface') || 'full', pixelRatio: Number(q.get('pr') || 0), screenW: Number(q.get('sw') || 0), screenH: Number(q.get('sh') || 0) }),
    modelBytes: async () => new Uint8Array(await (await fetch(q.get('model'))).arrayBuffer()),
    bodyRect: (r) => post('rect', r),
    stats: (s) => post('stats', s),
    event: (e) => post('evt', e),
  };
})();
