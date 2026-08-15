const { app, BrowserWindow, ipcMain, dialog } = require('electron');
const path = require('node:path');
const { spawn } = require('node:child_process');
const fs = require('node:fs');

// Windows 主控台預設 cp950 無法編碼部分字元，強制 Python 子程序使用 UTF-8
process.env.PYTHONUTF8 = '1';
process.env.PYTHONIOENCODING = 'utf-8';

//
// 主視窗
//
function createWindow() {
  const win = new BrowserWindow({
    width: 900,
    height: 700,
    webPreferences: {
      preload: path.join(__dirname, 'preload.js'),
      contextIsolation: true,
      enableRemoteModule: false,
      nodeIntegration: false,
    }
  });

  win.loadFile('gui/index.html');
}

app.whenReady().then(() => {
  createWindow();

  app.on('activate', () => {
    if (BrowserWindow.getAllWindows().length === 0) {
      createWindow();
    }
  });
});

app.on('window-all-closed', () => {
  if (process.platform !== 'darwin') {
    app.quit();
  }
});

// 執行 Python 指令並即時把輸出推送到 renderer
function runPython(event, args, pythonArgs) {
  return new Promise((resolve, reject) => {
    const pythonProcess = spawn('python', ['-u', path.join(__dirname, 'main.py'), ...pythonArgs]);

    let stdout = '';
    let stderr = '';

    pythonProcess.stdout.on('data', (data) => {
      const text = data.toString();
      stdout += text;
      event.sender.send('task-progress', text);
    });

    pythonProcess.stderr.on('data', (data) => {
      const text = data.toString();
      stderr += text;
      event.sender.send('task-progress', text); // tqdm 進度條寫在 stderr
    });

    pythonProcess.on('error', (err) => {
      event.sender.send('task-progress', `\n[啟動失敗] ${err.message}\n`);
      reject(err);
    });

    pythonProcess.on('close', (code) => {
      if (code !== 0) {
        reject(new Error(`Process exited with code ${code}: ${stderr}`));
        return;
      }
      resolve({ stdout, stderr });
    });
  });
}

// Handle encode request
ipcMain.handle('encode-file', async (event, args) => {
  return runPython(event, args, [
    'encode',
    args.input,
    '-o', args.output,
    '--block-size', args.blockSize.toString(),
    '--movement', args.movement.toString(),
    '--grid-spacing', args.gridSpacing.toString(),
    '--fps', args.fps.toString(),
    '--keyframe-interval', args.keyframeInterval.toString(),
    ...(args.noCompress ? ['--no-compress'] : []),
    ...(args.noRS ? ['--no-rs'] : []),
    ...(args.quiet ? ['-q'] : [])
  ]);
});

// Handle decode request
ipcMain.handle('decode-file', async (event, args) => {
  return runPython(event, args, [
    'decode',
    args.input,
    '-o', args.output,
    '--block-size', args.blockSize.toString(),
    '--movement', args.movement.toString(),
    '--grid-spacing', args.gridSpacing.toString(),
    '--keyframe-interval', args.keyframeInterval.toString(),
    ...(args.noDecompress ? ['--no-decompress'] : []),
    ...(args.noRS ? ['--no-rs'] : []),
    ...(args.quiet ? ['-q'] : [])
  ]);
});

// Handle info request
ipcMain.handle('info-file', async (event, args) => {
  return runPython(event, args, ['info', args.input]);
});

// ── 檔案對話框 ──────────────────────────────────────────────
ipcMain.handle('open-file-dialog', async (event) => {
  const win = BrowserWindow.fromWebContents(event.sender);
  const result = await dialog.showOpenDialog(win, {
    properties: ['openFile'],
    filters: [
      { name: 'All Files', extensions: ['*'] },
      { name: 'Videos', extensions: ['mp4', 'avi', 'mkv'] },
      { name: 'Text', extensions: ['txt'] },
    ]
  });
  return result.canceled ? null : result.filePaths[0];
});

ipcMain.handle('save-file-dialog', async (event, defaultName = 'output.mp4') => {
  const win = BrowserWindow.fromWebContents(event.sender);
  const result = await dialog.showSaveDialog(win, {
    defaultPath: defaultName,
  });
  return result.canceled || !result.filePath ? null : result.filePath;
});

ipcMain.handle('select-directory', async (event) => {
  const win = BrowserWindow.fromWebContents(event.sender);
  const result = await dialog.showOpenDialog(win, {
    properties: ['openDirectory', 'createDirectory'],
  });
  return result.canceled ? null : result.filePaths[0];
});