# Infinite Storage Glitch — Motion Vector Edition

![version](https://img.shields.io/badge/version-1.0.0-blue)
![license](https://img.shields.io/badge/license-MIT-green)

利用方塊的**運動向量 (Motion Vector)** 編碼資料到影片中，順應影片壓縮演算法的特性。

---

## 🚀 快速開始

### 1. 安裝 Python 依賴

```bash
pip install -r requirements.txt
```

### 2. 安裝 NPM 套件

```bash
npm install
```

### 3. 使用 CLI（`isg` 指令）

**編碼檔案到影片：**

```bash
npx isg encode secret.txt -o secret.mp4
```

**自訂參數：**

```bash
npx isg encode data.bin -o data.mp4 --block-size 16 --movement 4 --grid-spacing 32 --fps 30
```

**解碼影片還原檔案：**

```bash
npx isg decode secret.mp4 -o ./output
```

**查看影片資訊：**

```bash
npx isg info secret.mp4
```

編碼完成後，CLI 會自動印出**完整絕對路徑**：
```
▶ 目標輸出: C:\Users\...\output.mp4
...
✅ 編碼完成! 檔案路徑:
   C:\Users\...\output.mp4
```

---

## 🖥️ GUI 圖形介面

提供選項式操作，不用記指令：

```bash
npm run gui
```

或

```bash
npm start
```

### GUI 功能

- **編碼面板**：選擇來源檔案 → 設定參數（Block Size、Movement、FPS...）→ 點擊「開始編碼」→ 看到綠色路徑結果
- **解碼面板**：選擇影片 → 選擇輸出資料夾 → 點擊「開始解碼」
- **資訊面板**：看影片解析度、FPS、幀數

---

## 📦 發佈 NPM 套件

此專案已設定為 **CLI NPM 套件**，提供 `isg` 指令。

### 發佈步驟

```bash
# 1. 登入 NPM (需要先有 npm 帳號)
npm login

# 2. 發佈 (需在 package.json 中設定 name, version)
npm publish

# 3. 安裝試用
npm install -g infinite-storage-glitch-mv
isg encode test.txt -o test.mp4
```

### 技術規格

| 欄位 | 值 |
|------|-----|
| Package name | `infinite-storage-glitch-mv` |
| CLI 指令 | `isg` |
| Entry point | `bin/isg.js` |
| 底層 | Node.js spawn → Python 的 `main.py` |

---

## 🔧 技術參數

| 參數 | 預設值 | 說明 |
|------|--------|------|
| `--block-size` | 16 | 方塊大小 (像素) |
| `--movement` | 4 | 移動量 (像素) |
| `--grid-spacing` | 32 | 網格間距 (像素) |
| `--fps` | 30 | 影片幀率 |
| `--keyframe-interval` | 30 | Keyframe 間隔 |
| `--no-compress` | | 停用壓縮 |
| `--no-rs` | | 停用 Reed-Solomon ECC |

---

## 📁 專案結構

```
Infinite_Storage_Glitch_MV/
├── package.json          # NPM 套件設定（CLI 入口）
├── bin/isg.js            # CLI 指令入口
├── electron-main.js      # Electron 主進程（GUI 用）
├── preload.js            # Electron preload（安全橋接）
├── gui/
│   ├── index.html        # GUI 畫面
│   └── renderer.js       # GUI 前端邏輯
├── main.py               # Python CLI 主程式
├── mv_encoder.py         # 運動向量編碼器
├── mv_decoder.py         # 運動向量解碼器
├── mv_utils.py           # 共用工具函數
├── requirements.txt      # Python 依賴
└── tests/
    └── test_e2e.py       # 端到端測試
```

---

## 授權

MIT License
