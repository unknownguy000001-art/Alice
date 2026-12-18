const { contextBridge, ipcRenderer } = require('electron');
contextBridge.exposeInMainWorld('spike', {
  config: () => ipcRenderer.invoke('config'),
  modelBytes: () => ipcRenderer.invoke('model'),
  bodyRect: (r) => ipcRenderer.send('body-rect', r),
  stats: (s) => ipcRenderer.send('stats', s),
  event: (e) => ipcRenderer.send('evt', e),
});
