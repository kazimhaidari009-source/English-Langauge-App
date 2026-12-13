const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("clearpath", {
  desktop: true,
  platform: process.platform,
  getApiToken: () => ipcRenderer.invoke("clearpath:api-token"),
});
