"use strict";

// ── Tab 切換 ──────────────────────────────────────────────
const tabs = document.querySelectorAll('.tab');
tabs.forEach((tab) => {
  tab.addEventListener('click', () => {
    document.querySelectorAll('.tab').forEach((t) => t.classList.remove('active'));
    document.querySelectorAll('.panel').forEach((p) => p.classList.remove('active'));
    tab.classList.add('active');
    document.getElementById(tab.dataset.tab).classList.add('active');
  });
});

// ── 輔助函式 ──────────────────────────────────────────────
function log(id, text) {
  const el = document.getElementById(id);
  el.textContent = (el.textContent === '' ? '' : el.textContent + '\n') + text;
  el.scrollTop = el.scrollHeight;
}

function showResult(id, title, path) {
  const el = document.getElementById(id);
  el.innerHTML = `<b>${title}</b><br>${path}`;
  el.classList.add('show');
}

function hideResult(id) {
  document.getElementById(id).classList.remove('show');
}

function getNum(id, fallback) {
  const v = parseInt(document.getElementById(id).value, 10);
  return Number.isFinite(v) ? v : fallback;
}

// 目前正在執行的 log 區塊 (供即時進度串流寫入)
let activeLogId = null;

function appendProgress(text) {
  if (!activeLogId) return;
  const el = document.getElementById(activeLogId);
  el.textContent += text;
  el.scrollTop = el.scrollHeight;
}

// 接收主程序即時推送的 Python 輸出 (含 tqdm 進度條)
window.electronAPI.onProgress((text) => appendProgress(text));

async function runTask(apiCall, args, { logId, resultId, resultTitle }) {
  hideResult(resultId);
  log(logId, '── 開始執行 ──');
  activeLogId = logId;
  try {
    const data = await apiCall(args);
    const { stdout } = data;

    // 從輸出中抓出路徑 (Encode 的 "Output: xxx" / "Encoded: xxx" / "Decoded: xxx")
    const m = stdout.match(/(?:Encoded|Output|Decoded):\s*(.+)/);
    const path = m ? m[1].trim() : (args.output || '');
    if (path) showResult(resultId, resultTitle, path);
    log(logId, '── 完成 ✅ ──');
  } catch (err) {
    log(logId, `\n❌ 錯誤: ${err.message}`);
  } finally {
    activeLogId = null;
  }
}

// ── 編碼面板 ──────────────────────────────────────────────
document.getElementById('enc-browse').addEventListener('click', async () => {
  const p = await window.electronAPI.openFileDialog();
  if (p) {
    document.getElementById('enc-input').value = p;
    // 自動產生預設輸出檔名
    if (!document.getElementById('enc-output').value) {
      const base = p.replace(/\.[^.]+$/, '');
      document.getElementById('enc-output').value = base + '_encoded.mp4';
    }
  }
});

document.getElementById('enc-save').addEventListener('click', async () => {
  const p = await window.electronAPI.saveFileDialog('output.mp4');
  if (p) document.getElementById('enc-output').value = p;
});

document.getElementById('enc-run').addEventListener('click', () => {
  const input = document.getElementById('enc-input').value.trim();
  const output = document.getElementById('enc-output').value.trim();
  if (!input || !output) {
    log('enc-log', '❌ 請先選擇來源檔案與輸出位置');
    return;
  }
  runTask(
    (a) => window.electronAPI.encodeFile(a),
    {
      input,
      output,
      blockSize: getNum('enc-block', 16),
      movement: getNum('enc-move', 4),
      gridSpacing: getNum('enc-grid', 32),
      fps: getNum('enc-fps', 30),
      keyframeInterval: getNum('enc-kf', 30),
      noCompress: false,
      noRS: false,
      quiet: false,
    },
    { logId: 'enc-log', resultId: 'enc-result', resultTitle: '✅ 編碼完成! 檔案路徑:' }
  );
});

// ── 解碼面板 ──────────────────────────────────────────────
document.getElementById('dec-browse').addEventListener('click', async () => {
  const p = await window.electronAPI.openFileDialog();
  if (p) document.getElementById('dec-input').value = p;
});

document.getElementById('dec-dir').addEventListener('click', async () => {
  const p = await window.electronAPI.selectDirectory();
  if (p) document.getElementById('dec-output').value = p;
});

document.getElementById('dec-run').addEventListener('click', () => {
  const input = document.getElementById('dec-input').value.trim();
  const output = document.getElementById('dec-output').value.trim();
  if (!input || !output) {
    log('dec-log', '❌ 請先選擇影片與輸出目錄');
    return;
  }
  runTask(
    (a) => window.electronAPI.decodeFile(a),
    {
      input,
      output,
      blockSize: getNum('dec-block', 16),
      movement: getNum('dec-move', 4),
      gridSpacing: getNum('dec-grid', 32),
      keyframeInterval: 30,
      noDecompress: false,
      noRS: false,
      quiet: false,
    },
    { logId: 'dec-log', resultId: 'dec-result', resultTitle: '✅ 解碼完成! 檔案路徑:' }
  );
});

// ── 資訊面板 ──────────────────────────────────────────────
document.getElementById('info-browse').addEventListener('click', async () => {
  const p = await window.electronAPI.openFileDialog();
  if (p) document.getElementById('info-input').value = p;
});

document.getElementById('info-run').addEventListener('click', () => {
  const input = document.getElementById('info-input').value.trim();
  if (!input) {
    log('info-log', '❌ 請先選擇影片');
    return;
  }
  (async () => {
    const data = await window.electronAPI.infoFile({ input });
    log('info-log', (data.stdout || '').trim());
  })().catch((err) => log('info-log', `❌ 錯誤: ${err.message}`));
});