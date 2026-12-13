const { app, BrowserWindow, dialog, ipcMain, shell } = require("electron");
const { spawn } = require("node:child_process");
const { randomBytes } = require("node:crypto");
const fs = require("node:fs");
const path = require("node:path");
const { pathToFileURL } = require("node:url");

let backendProcess;
let mainWindow;
const desktopApiToken = randomBytes(32).toString("hex");

if (app.isPackaged) {
  app.setPath("userData", path.join(app.getPath("appData"), "Clearpath English"));
}

async function startBackend() {
  const userData = app.getPath("userData");
  fs.mkdirSync(userData, { recursive: true });
  const dataPath = path.join(userData, "data");
  const executable = path.join(process.resourcesPath, "backend", "ClearpathAPI.exe");
  backendProcess = spawn(executable, [], {
    cwd: userData,
    env: {
      ...process.env,
      CLEARPATH_DATA_DIR: dataPath,
      CLEARPATH_CONFIG_DIR: userData,
      CLEARPATH_CORS_ORIGINS: "null",
      CLEARPATH_DESKTOP_TOKEN: desktopApiToken,
    },
    windowsHide: true,
    stdio: ["ignore", "pipe", "pipe"],
  });
  const log = fs.createWriteStream(path.join(userData, "backend.log"), { flags: "a" });
  backendProcess.stdout.pipe(log);
  backendProcess.stderr.pipe(log);
  backendProcess.on("error", (error) => {
    dialog.showErrorBox("Clearpath API could not start", error.message);
  });

  for (let attempt = 0; attempt < 40; attempt += 1) {
    if (backendProcess.exitCode !== null) {
      throw new Error("The bundled API process exited before it became ready. See backend.log in the app data folder.");
    }
    try {
      const response = await fetch("http://127.0.0.1:8000/api/health", {
        headers: { Authorization: `Bearer ${desktopApiToken}` },
      });
      if (response.ok) {
        const status = await response.json();
        if (status.service === "clearpath-english" && status.desktop_api_token_required === true) return;
      }
    } catch {
      await new Promise((resolve) => setTimeout(resolve, 500));
    }
  }
  backendProcess.kill();
  throw new Error("The bundled API did not respond on port 8000. See backend.log in the app data folder.");
}

function createWindow() {
  mainWindow = new BrowserWindow({
    width: 1440,
    height: 940,
    minWidth: 980,
    minHeight: 680,
    backgroundColor: "#f7f8fa",
    title: "Clearpath English",
    webPreferences: {
      preload: path.join(__dirname, "preload.cjs"),
      contextIsolation: true,
      nodeIntegration: false,
      sandbox: true,
      webSecurity: true,
    },
  });
  const devUrl = process.env.VITE_DEV_SERVER_URL || "http://127.0.0.1:5173";
  const appUrl = app.isPackaged
    ? pathToFileURL(path.join(__dirname, "..", "dist", "index.html")).href
    : devUrl;
  mainWindow.webContents.on("will-navigate", (event, url) => {
    if (url !== appUrl) event.preventDefault();
  });
  mainWindow.webContents.setWindowOpenHandler(({ url }) => {
    shell.openExternal(url);
    return { action: "deny" };
  });
  if (!app.isPackaged) {
    mainWindow.loadURL(devUrl);
  } else {
    mainWindow.loadFile(path.join(__dirname, "..", "dist", "index.html"));
  }
  mainWindow.on("closed", () => {
    mainWindow = null;
  });
}

ipcMain.handle("clearpath:api-token", (event) => {
  if (!mainWindow || event.senderFrame !== mainWindow.webContents.mainFrame) {
    throw new Error("The desktop API credential is available only to the Clearpath window.");
  }
  return desktopApiToken;
});

app.whenReady().then(async () => {
  if (app.isPackaged) {
    try {
      await startBackend();
    } catch (error) {
      dialog.showErrorBox("Clearpath could not start", error instanceof Error ? error.message : String(error));
      app.quit();
      return;
    }
  }
  createWindow();
  app.on("activate", () => {
    if (BrowserWindow.getAllWindows().length === 0) createWindow();
  });
});

app.on("window-all-closed", () => {
  if (process.platform !== "darwin") app.quit();
});

app.on("before-quit", () => {
  if (backendProcess && backendProcess.exitCode === null) backendProcess.kill();
});
