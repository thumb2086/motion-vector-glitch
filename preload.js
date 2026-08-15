const { contextBridge, ipcRenderer } = require('electron');

contextBridge.exposeInMainWorld('electronAPI', {
  encodeFile: (args) => ipcRenderer.invoke('encode-file', args),
  decodeFile: (args) => ipcRenderer.invoke('decode-file', args),
  infoFile: (args) => ipcRenderer.invoke('info-file', args),
  openFileDialog: (options) => ipcRenderer.invoke('open-file-dialog', options),
  saveFileDialog: (options) => ipcRenderer.invoke('save-file-dialog', options),
  selectDirectory: (options) => ipcRenderer.invoke('select-directory', options)
});