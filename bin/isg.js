#!/usr/bin/env node
"use strict";

/**
 * isg — Infinite Storage Glitch 運動向量編碼 CLI
 *
 * 執行:
 *   isg encode <file> -o output.mp4 [選項]
 *   isg decode <video> -o <dir> [選項]
 *   isg info <video>
 *
 * 內部呼叫 Python 的 main.py，所有選項原封透傳。
 * 編碼完成會額外印出「完整絕對路徑」方便你複製。
 */

const { spawn, spawnSync } = require('node:child_process');
const path = require('node:path');
const fs = require('node:fs');

// Windows 主控台 cp950 無法編碼部分字元，強制 Python 子程序使用 UTF-8
process.env.PYTHONUTF8 = '1';
process.env.PYTHONIOENCODING = 'utf-8';

const MAIN_PY = path.join(__dirname, '..', 'main.py');

function findPythonCmd() {
  // 依序嘗試 python / python3 / py
  const candidates = process.platform === 'win32'
    ? ['python', 'py', 'python3']
    : ['python3', 'python'];
  for (const c of candidates) {
    try {
      const r = spawnSync(c, ['--version'], { stdio: 'ignore' });
      if (r.status === 0) return c;
    } catch (e) { /* 繼續嘗試 */ }
  }
  return null;
}

function printUsage() {
  const lines = [
    '',
    'Infinite Storage Glitch — Motion Vector Edition CLI',
    '',
    '用法:',
    '  isg encode <input_file> -o <output.mp4> [選項]',
    '  isg decode <input_video> -o <output_dir> [選項]',
    '  isg info <input_video>',
    '',
    '編碼選項:',
    '  --block-size 16 / --movement 4 / --grid-spacing 32',
    '  --fps 30 / --keyframe-interval 30',
    '  --no-compress / --no-rs / -q',
    '',
    '解碼選項:',
    '  --block-size 16 / --movement 4 / --grid-spacing 32',
    '  --keyframe-interval 30 / --no-decompress / --no-rs / -q',
    '',
  ];
  console.log(lines.join('\n'));
}

function resolveOutputPath(args, flag) {
  for (let i = 0; i < args.length; i++) {
    if (args[i] === flag || (flag.length > 2 && args[i] === flag.slice(0, 2))) {
      if (args[i + 1] && !args[i + 1].startsWith('-')) {
        return path.resolve(args[i + 1]);
      }
    }
  }
  return null;
}

function main() {
  const args = process.argv.slice(2);
  const cmd = args[0];

  if (!cmd || !['encode', 'decode', 'info'].includes(cmd)) {
    printUsage();
    process.exit(cmd ? 1 : 0);
  }

  const pythonCmd = findPythonCmd();
  if (!pythonCmd) {
    console.error('找不到 Python。請先安裝 Python 3 並加入 PATH。');
    process.exit(1);
  }

  if (!fs.existsSync(MAIN_PY)) {
    console.error(`找不到 main.py: ${MAIN_PY}`);
    process.exit(1);
  }

  // 編碼完要特別告知輸出「完整絕對路徑」
  if (cmd === 'encode') {
    const outPath = resolveOutputPath(args.slice(1), '-o');
    if (outPath) {
      console.log(`▶ 目標輸出: ${outPath}`);
    }
  }
  if (cmd === 'decode') {
    const outPath = resolveOutputPath(args.slice(1), '-o');
    if (outPath) {
      console.log(`▶ 輸出目錄: ${path.resolve(outPath)}`);
    }
  }

  const child = spawn(pythonCmd, ['-u', MAIN_PY, ...args], { stdio: 'inherit' });

  child.on('close', (code) => {
    // 編碼完成再印一次絕對路徑，確保你一眼看到
    if (code === 0 && cmd === 'encode') {
      const outPath = resolveOutputPath(args.slice(1), '-o');
      if (outPath) {
        console.log('\n✅ 編碼完成! 檔案路徑:');
        console.log(`   ${outPath}`);
      }
    }
    process.exit(code);
  });

  child.on('error', (err) => {
    console.error('無法啟動 Python 子程序:', err.message);
    process.exit(1);
  });
}

main();