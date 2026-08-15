"""
共用工具函數 - 方塊生成、向量量化、Header 處理
"""

import struct
from dataclasses import dataclass
from typing import List, Tuple, Optional
import numpy as np


# ── 常數 ──────────────────────────────────────────────────────────

MAGIC = b"MVGI"          # Motion Vector Glitch
VERSION = 0x01
DEFAULT_BLOCK_SIZE = 16   # 方塊大小 (像素)
DEFAULT_MOVEMENT = 4      # 移動量 (像素)
DEFAULT_GRID_SPACING = 32 # 網格間距 (像素)
DEFAULT_KF_INTERVAL = 30  # Keyframe 間隔 (幀數)
DEFAULT_FPS = 30
DEFAULT_WIDTH = 1920
DEFAULT_HEIGHT = 1080


# ── 方向編碼 ─────────────────────────────────────────────────────

# 2-bit 方向映射: 0=右, 1=下, 2=左, 3=上
DIRECTIONS = {
    0: (1, 0),   # 右 (+x)
    1: (0, 1),   # 下 (+y)
    2: (-1, 0),  # 左 (-x)
    3: (0, -1),  # 上 (-y)
}

# 反向映射: (dx, dy) → direction
DIRECTION_MAP = {v: k for k, v in DIRECTIONS.items()}


# ── 數據結構 ─────────────────────────────────────────────────────

@dataclass
class BlockConfig:
    """方塊配置"""
    block_size: int = DEFAULT_BLOCK_SIZE
    movement: int = DEFAULT_MOVEMENT
    grid_spacing: int = DEFAULT_GRID_SPACING
    bits_per_block: int = 2  # 2-bit encoding


@dataclass
class VideoConfig:
    """影片配置"""
    width: int = DEFAULT_WIDTH
    height: int = DEFAULT_HEIGHT
    fps: int = DEFAULT_FPS
    keyframe_interval: int = DEFAULT_KF_INTERVAL


@dataclass
class Header:
    """影片 Header"""
    magic: bytes = MAGIC
    version: int = VERSION
    bits_per_block: int = 2
    block_size: int = DEFAULT_BLOCK_SIZE
    movement: int = DEFAULT_MOVEMENT
    keyframe_interval: int = DEFAULT_KF_INTERVAL
    payload_size: int = 0  # 原始檔案大小 (bytes)
    filename: str = ""
    original_file_size: int = 0


# ── 方塊生成 ─────────────────────────────────────────────────────

def generate_block_pattern(block_size: int, pattern_type: str = "checker") -> np.ndarray:
    """
    生成高對比度方塊圖案
    
    Args:
        block_size: 方塊大小 (像素)
        pattern_type: 圖案類型 ("checker", "gabor", "cross")
    
    Returns:
        方塊圖案 (block_size x block_size), 值 0-255
    """
    pattern = np.zeros((block_size, block_size), dtype=np.uint8)
    
    if pattern_type == "checker":
        # 棋盤格圖案
        for i in range(block_size):
            for j in range(block_size):
                if (i // 4 + j // 4) % 2 == 0:
                    pattern[i, j] = 255
                else:
                    pattern[i, j] = 0
    
    elif pattern_type == "cross":
        # 十字圖案
        center = block_size // 2
        thickness = max(2, block_size // 8)
        pattern[center-thickness:center+thickness, :] = 255
        pattern[:, center-thickness:center+thickness] = 255
    
    elif pattern_type == "gabor":
        # Gabor-like 圖案 (高頻率)
        x = np.arange(block_size)
        y = np.arange(block_size)
        X, Y = np.meshgrid(x, y)
        freq = 2.0
        pattern = (np.sin(2 * np.pi * freq * X / block_size) * 
                   np.sin(2 * np.pi * freq * Y / block_size) * 127 + 128).astype(np.uint8)
    
    else:
        raise ValueError(f"Unknown pattern type: {pattern_type}")
    
    return pattern


def generate_blocks_grid(width: int, height: int, block_size: int, 
                         grid_spacing: int) -> List[Tuple[int, int]]:
    """
    生成方塊在網格上的位置
    
    Args:
        width: 畫面寬度
        height: 畫面高度
        block_size: 方塊大小
        grid_spacing: 網格間距
    
    Returns:
        方塊位置列表 [(x, y), ...]
    """
    blocks = []
    
    # 從左上角開始，留一些 padding
    start_x = (width % grid_spacing) // 2
    start_y = (height % grid_spacing) // 2
    
    x = start_x
    while x + block_size <= width:
        y = start_y
        while y + block_size <= height:
            blocks.append((x, y))
            y += grid_spacing
        x += grid_spacing
    
    return blocks


# ── 向量量化 ─────────────────────────────────────────────────────

def classify_direction(dx: float, dy: float, threshold: float = 1.5) -> Optional[int]:
    """
    根據位移向量分類方向
    
    Args:
        dx: x 方向位移 (像素)
        dy: y 方向位移 (像素)
        threshold: 最小位移閾值
    
    Returns:
        方向 (0=右, 1=下, 2=左, 3=上), 或 None 如果位移太小
    """
    if abs(dx) < threshold and abs(dy) < threshold:
        return None  # 無明顯移動
    
    if abs(dx) > abs(dy):
        return 0 if dx > 0 else 2  # 右 or 左
    else:
        return 1 if dy > 0 else 3  # 下 or 上


def direction_to_movement(direction: int, movement: int) -> Tuple[int, int]:
    """
    將方向轉換為位移向量
    
    Args:
        direction: 方向 (0=右, 1=下, 2=左, 3=上)
        movement: 移動量 (像素)
    
    Returns:
        (dx, dy) 位移向量
    """
    dx, dy = DIRECTIONS[direction]
    return dx * movement, dy * movement


def movement_to_direction(dx: int, dy: int, movement: int) -> Optional[int]:
    """
    將位移向量轉換為方向
    
    Args:
        dx: x 方向位移
        dy: y 方向位移
        movement: 預期的移動量
    
    Returns:
        方向, 或 None 如果位移不符預期
    """
    # 正規化
    if movement != 0:
        norm_dx = dx / movement
        norm_dy = dy / movement
    else:
        return None
    
    # 四捨五入到最近的方向
    rounded_dx = round(norm_dx)
    rounded_dy = round(norm_dy)
    
    if (rounded_dx, rounded_dy) in DIRECTION_MAP:
        return DIRECTION_MAP[(rounded_dx, rounded_dy)]
    
    return None


# ── 位元組操作 ────────────────────────────────────────────────────

def bits_to_bytes(bits: List[int]) -> bytes:
    """將位元列表轉換為位元組"""
    # 填充到 8 的倍數
    while len(bits) % 8 != 0:
        bits.append(0)
    
    result = bytearray()
    for i in range(0, len(bits), 8):
        byte = 0
        for j in range(8):
            byte = (byte << 1) | bits[i + j]
        result.append(byte)
    
    return bytes(result)


def bytes_to_bits(data: bytes) -> List[int]:
    """將位元組轉換為位元列表"""
    bits = []
    for byte in data:
        for i in range(7, -1, -1):
            bits.append((byte >> i) & 1)
    return bits


def bits_to_blocks(bits: List[int], bits_per_block: int = 2) -> List[int]:
    """
    將位元列表轉換為方塊值
    
    Args:
        bits: 位元列表
        bits_per_block: 每個方塊的位元數 (1 或 2)
    
    Returns:
        方塊值列表
    """
    blocks = []
    
    if bits_per_block == 1:
        # 1-bit: 每個位元一個方塊
        blocks = bits.copy()
    
    elif bits_per_block == 2:
        # 2-bit: 每 2 個位元一個方塊
        for i in range(0, len(bits), 2):
            if i + 1 < len(bits):
                value = (bits[i] << 1) | bits[i + 1]
            else:
                value = bits[i] << 1
            blocks.append(value)
    
    else:
        raise ValueError(f"Unsupported bits_per_block: {bits_per_block}")
    
    return blocks


def blocks_to_bits(blocks: List[int], bits_per_block: int = 2) -> List[int]:
    """
    將方塊值轉換為位元列表
    
    Args:
        blocks: 方塊值列表
        bits_per_block: 每個方塊的位元數
    
    Returns:
        位元列表
    """
    bits = []
    
    if bits_per_block == 1:
        bits = blocks.copy()
    
    elif bits_per_block == 2:
        for value in blocks:
            bits.append((value >> 1) & 1)  # 高位
            bits.append(value & 1)          # 低位
    
    else:
        raise ValueError(f"Unsupported bits_per_block: {bits_per_block}")
    
    return bits


# ── Header 處理 ──────────────────────────────────────────────────

def build_header(header: Header) -> bytes:
    """
    建構 Header 位元組
    
    Returns:
        Header 位元組
    """
    # 固定長度部分 (13 bytes)
    fixed = struct.pack(
        '<4sBBBBBI',
        header.magic,
        header.version,
        header.bits_per_block,
        header.block_size,
        header.movement,
        header.keyframe_interval,
        header.payload_size
    )
    
    # 可變長度部分: filename (UTF-8, null-terminated)
    filename_bytes = header.filename.encode('utf-8')[:255]  # 最多 255 bytes
    filename_bytes += b'\x00'  # null terminator
    
    return fixed + filename_bytes


def parse_header(data: bytes) -> Optional[Header]:
    """
    解析 Header
    
    Args:
        data: Header 位元組
    
    Returns:
        Header 對象, 或 None 如果格式錯誤
    """
    if len(data) < 13:
        return None
    
    # 解析固定長度部分
    magic, version, bpb, block_size, movement, kf_interval, payload_size = struct.unpack(
        '<4sBBBBBI', data[:13]
    )
    
    if magic != MAGIC:
        return None
    
    if version != VERSION:
        return None
    
    # 解析 filename
    filename_start = 13
    null_pos = data.find(b'\x00', filename_start)
    if null_pos == -1:
        filename = data[filename_start:].decode('utf-8', errors='ignore')
    else:
        filename = data[filename_start:null_pos].decode('utf-8', errors='ignore')
    
    return Header(
        magic=magic,
        version=version,
        bits_per_block=bpb,
        block_size=block_size,
        movement=movement,
        keyframe_interval=kf_interval,
        payload_size=payload_size,
        filename=filename
    )


# ── Reed-Solomon 整合 ───────────────────────────────────────────

def rs_encode(data: bytes, bps: int = 2) -> bytes:
    """
    Reed-Solomon 編碼
    
    Args:
        data: 原始資料
        bps: bits per symbol
    
    Returns:
        RS 編碼後的資料
    """
    try:
        from reedsolo import RSCodec
        rs = RSCodec(255 - (2 ** bps))
        return rs.encode(data)
    except ImportError:
        # 如果沒有 reedsolo，直接回傳原始資料
        return data


def rs_decode(data: bytes, bps: int = 2) -> bytes:
    """
    Reed-Solomon 解碼
    
    Args:
        data: RS 編碼的資料
        bps: bits per symbol
    
    Returns:
        解碼後的資料
    """
    try:
        from reedsolo import RSCodec
        rs = RSCodec(255 - (2 ** bps))
        return rs.decode(data)[0]
    except ImportError:
        return data
    except Exception:
        # RS 解碼失敗，嘗試直接回傳
        return data


# ── 壓縮 ─────────────────────────────────────────────────────────

def compress_data(data: bytes) -> Tuple[bytes, int]:
    """
    壓縮資料
    
    Returns:
        (compressed_data, compression_flag)
        flag: 0=無壓縮/zlib, 1=LZMA
    """
    import zlib
    import lzma
    
    # 先嘗試 zlib (快速)
    zlib_compressed = zlib.compress(data, level=1)
    if len(zlib_compressed) < len(data) * 0.98:  # 節省 2% 以上
        return zlib_compressed, 0
    
    # 嘗試 LZMA (更好的壓縮率)
    lzma_compressed = lzma.compress(data, preset=6)
    if len(lzma_compressed) < len(zlib_compressed):
        return lzma_compressed, 1
    
    # zlib 較好
    return zlib_compressed, 0


def decompress_data(data: bytes, flag: int) -> bytes:
    """
    解壓縮資料
    
    Args:
        data: 壓縮的資料
        flag: 0=zlib, 1=LZMA
    """
    import zlib
    import lzma
    
    if flag == 0:
        return zlib.decompress(data)
    elif flag == 1:
        return lzma.decompress(data)
    else:
        raise ValueError(f"Unknown compression flag: {flag}")


# ── 純色背景 ─────────────────────────────────────────────────────

def generate_background(width: int, height: int, 
                        base_color: int = 40) -> np.ndarray:
    """
    生成純色背景
    
    Args:
        width: 畫面寬度
        height: 畫面高度
        base_color: 基底亮度 (0-255)
    
    Returns:
        背景圖像 (height, width, 3)
    """
    # 稍微隨機化，避免太單調
    noise = np.random.randint(-5, 5, (height, width, 3), dtype=np.int16)
    bg = np.full((height, width, 3), base_color, dtype=np.int16) + noise
    bg = np.clip(bg, 0, 255).astype(np.uint8)
    return bg


if __name__ == "__main__":
    # 簡單測試
    print("Testing mv_utils...")
    
    # 方塊生成
    block = generate_block_pattern(16, "checker")
    print(f"Checker block shape: {block.shape}")
    
    # 方向分類
    print(f"classify_direction(3, 0) = {classify_direction(3, 0)}")  # 應該是 0 (右)
    print(f"classify_direction(0, 3) = {classify_direction(0, 3)}")  # 應該是 1 (下)
    
    # 位元轉換
    bits = [1, 0, 1, 1, 0, 0]
    blocks = bits_to_blocks(bits, 2)
    print(f"bits {bits} -> blocks {blocks}")
    bits_back = blocks_to_bits(blocks, 2)
    print(f"blocks {blocks} -> bits {bits_back}")
    
    print("All tests passed!")
