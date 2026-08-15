"""
光流/運動向量編碼器

將檔案轉換為影片，利用方塊的運動向量編碼二進位資料。
"""

import os
import sys
from pathlib import Path
from typing import List, Tuple, Optional
import numpy as np
import cv2
from tqdm import tqdm

from mv_utils import (
    Header, BlockConfig, VideoConfig,
    MAGIC, VERSION,
    generate_block_pattern, generate_blocks_grid, generate_background,
    direction_to_movement, bits_to_bytes, bytes_to_bits,
    bits_to_blocks, build_header,
    rs_encode, compress_data,
    DEFAULT_BLOCK_SIZE, DEFAULT_MOVEMENT, DEFAULT_GRID_SPACING,
    DEFAULT_KF_INTERVAL, DEFAULT_FPS, DEFAULT_WIDTH, DEFAULT_HEIGHT
)


class MVEncoder:
    """運動向量編碼器"""
    
    def __init__(self, 
                 block_config: Optional[BlockConfig] = None,
                 video_config: Optional[VideoConfig] = None):
        """
        初始化編碼器
        
        Args:
            block_config: 方塊配置
            video_config: 影片配置
        """
        self.block_cfg = block_config or BlockConfig()
        self.video_cfg = video_config or VideoConfig()
        
        # 產生方塊位置
        self.block_positions = generate_blocks_grid(
            self.video_cfg.width,
            self.video_cfg.height,
            self.block_cfg.block_size,
            self.block_cfg.grid_spacing
        )
        self.num_blocks = len(self.block_positions)
        
        # 產生方塊圖案
        self.block_pattern = generate_block_pattern(
            self.block_cfg.block_size, "checker"
        )
        
        # 計算每幀可容納的位元數
        self.bits_per_frame = self.num_blocks * self.block_cfg.bits_per_block
        self.bytes_per_frame = self.bits_per_frame // 8
        
    def _data_to_motion_vectors(self, data: bytes) -> List[int]:
        """
        將資料轉換為運動向量序列
        
        Args:
            data: 要編碼的資料
        
        Returns:
            方向列表 (0=右, 1=下, 2=左, 3=上)
        """
        # 將資料轉換為位元
        bits = bytes_to_bits(data)
        
        # 轉換為方塊值 (每 2 bits 一個方塊)
        block_values = bits_to_blocks(bits, self.block_cfg.bits_per_block)
        
        return block_values
    
    def _render_frame(self, 
                      background: np.ndarray,
                      current_positions: List[Tuple[int, int]],
                      block_values: List[int],
                      is_keyframe: bool = False) -> np.ndarray:
        """
        渲染單一幀
        
        Args:
            background: 背景圖像
            current_positions: 當前方塊位置列表 (已包含位移)
            block_values: 方塊值 (方向) 列表
            is_keyframe: 是否為 Keyframe
        
        Returns:
            渲染後的幀
        """
        frame = background.copy()
        block_size = self.block_cfg.block_size
        
        # 顏色: 0=紅, 1=綠, 2=藍, 3=黃
        colors = [
            (0, 0, 255),    # 紅 (右)
            (0, 255, 0),    # 綠 (下)
            (255, 0, 0),    # 藍 (左)
            (0, 255, 255),  # 黃 (上)
        ]
        
        for i, (x, y) in enumerate(current_positions):
            if i >= len(block_values):
                break
            
            value = block_values[i]
            
            # 根據值選擇顏色
            color = colors[value % 4]
            
            # 繪製實心方塊 (無邊框，為了顏色偵測更準確)
            block_colored = np.zeros((block_size, block_size, 3), dtype=np.uint8)
            block_colored[:, :, 0] = color[0]
            block_colored[:, :, 1] = color[1]
            block_colored[:, :, 2] = color[2]
            
            # 貼上到幀
            y1, y2 = y, y + block_size
            x1, x2 = x, x + block_size
            
            if y2 <= self.video_cfg.height and x2 <= self.video_cfg.width:
                frame[y1:y2, x1:x2] = block_colored
        
        return frame
    
    def encode(self, 
               input_path: str,
               output_path: str,
               compress: bool = True,
               use_rs: bool = True,
               verbose: bool = True) -> dict:
        """
        編碼檔案為影片
        
        Args:
            input_path: 輸入檔案路徑
            output_path: 輸出影片路徑
            compress: 是否壓縮
            use_rs: 是否使用 Reed-Solomon ECC
            verbose: 是否顯示詳細資訊
        
        Returns:
            編碼統計資訊
        """
        input_path = Path(input_path)
        output_path = Path(output_path)
        
        if not input_path.exists():
            raise FileNotFoundError(f"Input file not found: {input_path}")
        
        # 讀取原始檔案
        if verbose:
            print(f"Reading file: {input_path}")
        raw_data = input_path.read_bytes()
        original_size = len(raw_data)
        
        # 壓縮
        if compress:
            if verbose:
                print("Compressing...")
            compressed_data, comp_flag = compress_data(raw_data)
        else:
            compressed_data = raw_data
            comp_flag = 0
        
        # RS ECC
        if use_rs:
            if verbose:
                print("Applying Reed-Solomon ECC...")
            encoded_data = rs_encode(compressed_data, self.block_cfg.bits_per_block)
        else:
            encoded_data = compressed_data
        
        # 建構 Header
        header = Header(
            bits_per_block=self.block_cfg.bits_per_block,
            block_size=self.block_cfg.block_size,
            movement=self.block_cfg.movement,
            keyframe_interval=self.video_cfg.keyframe_interval,
            payload_size=len(encoded_data),
            filename=input_path.name,
            original_file_size=original_size
        )
        
        header_bytes = build_header(header)
        
        # 合併 header + payload
        full_data = header_bytes + encoded_data
        
        if verbose:
            print(f"Header size: {len(header_bytes)} bytes")
            print(f"Payload size: {len(encoded_data)} bytes")
            print(f"Total data: {len(full_data)} bytes")
            print(f"Blocks per frame: {self.num_blocks}")
            print(f"Bits per frame: {self.bits_per_frame}")
        
        # 轉換為運動向量
        motion_vectors = self._data_to_motion_vectors(full_data)
        
        # 計算需要的幀數
        frames_needed = (len(motion_vectors) + self.bits_per_frame - 1) // self.bits_per_frame
        
        # 加上 Keyframe 間隔 (每 kf_interval+1 幀有一個 Keyframe)
        kf_interval = self.video_cfg.keyframe_interval
        total_frames = frames_needed + frames_needed // kf_interval + 1
        
        if verbose:
            print(f"Data frames needed: {frames_needed}")
            print(f"Total frames (with keyframes): {total_frames}")
            print(f"Video duration: {total_frames / self.video_cfg.fps:.1f}s")
        
        # 產生背景
        background = generate_background(
            self.video_cfg.width,
            self.video_cfg.height,
            base_color=40
        )
        
        # 初始化影片寫入
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(
            str(output_path),
            fourcc,
            self.video_cfg.fps,
            (self.video_cfg.width, self.video_cfg.height)
        )
        
        try:
            # 寫入幀
            data_idx = 0
            frame_idx = 0
            
            # 追蹤每個方塊的當前位置
            current_positions = list(self.block_positions)
            
            with tqdm(total=total_frames, desc="Encoding", disable=not verbose) as pbar:
                while data_idx < len(motion_vectors):
                    # 判斷是否為 Keyframe
                    is_kf = (frame_idx % (kf_interval + 1) == 0)
                    
                    if is_kf:
                        # Keyframe: 重置所有方塊到基準位置
                        current_positions = list(self.block_positions)
                        # Keyframe 不消費資料
                        frame_vectors = [0] * self.bits_per_frame
                    else:
                        # 取出本幀的運動向量
                        frame_vectors = motion_vectors[data_idx:data_idx + self.bits_per_frame]
                        
                        # 更新每個方塊的位置
                        block_size = self.block_cfg.block_size
                        for i, value in enumerate(frame_vectors):
                            if i >= len(current_positions):
                                break
                            
                            dx, dy = direction_to_movement(value, self.block_cfg.movement)
                            x, y = current_positions[i]
                            
                            # 計算新位置
                            new_x = x + dx
                            new_y = y + dy
                            
                            # 確保不超出邊界 (clamping)
                            new_x = max(0, min(new_x, self.video_cfg.width - block_size))
                            new_y = max(0, min(new_y, self.video_cfg.height - block_size))
                            
                            current_positions[i] = (new_x, new_y)
                        
                        data_idx += self.bits_per_frame
                    
                    # 渲染幀
                    frame = self._render_frame(
                        background,
                        current_positions,
                        frame_vectors,
                        is_keyframe=is_kf
                    )
                    
                    # 直接以 BGR 格式寫入 (VideoWriter 期望 BGR)
                    out.write(frame)
                    
                    frame_idx += 1
                    pbar.update(1)
            
            # 確保至少有一個幀
            if frame_idx == 0:
                frame = self._render_frame(background, self.block_positions, [], is_keyframe=True)
                out.write(frame)
        
        finally:
            out.release()
        
        # 計算統計
        file_size = output_path.stat().st_size
        stats = {
            "input_file": str(input_path),
            "output_file": str(output_path),
            "original_size": original_size,
            "compressed_size": len(compressed_data),
            "encoded_size": len(encoded_data),
            "video_size": file_size,
            "expansion_ratio": file_size / original_size if original_size > 0 else 0,
            "total_frames": frame_idx,
            "duration_seconds": frame_idx / self.video_cfg.fps,
            "throughput_bps": (original_size * 8) / (frame_idx / self.video_cfg.fps) if frame_idx > 0 else 0,
        }
        
        if verbose:
            print("\n" + "=" * 50)
            print("Encoding complete!")
            print(f"Output: {output_path}")
            print(f"Video size: {file_size / 1024 / 1024:.2f} MB")
            print(f"Expansion ratio: {stats['expansion_ratio']:.2f}x")
            print(f"Duration: {stats['duration_seconds']:.1f}s")
            print(f"Throughput: {stats['throughput_bps']:.0f} bps")
        
        return stats


def encode_file(input_path: str,
                output_path: str,
                block_size: int = DEFAULT_BLOCK_SIZE,
                movement: int = DEFAULT_MOVEMENT,
                grid_spacing: int = DEFAULT_GRID_SPACING,
                fps: int = DEFAULT_FPS,
                keyframe_interval: int = DEFAULT_KF_INTERVAL,
                compress: bool = True,
                use_rs: bool = True,
                verbose: bool = True) -> dict:
    """
    便捷函數: 編碼檔案為影片
    """
    block_config = BlockConfig(
        block_size=block_size,
        movement=movement,
        grid_spacing=grid_spacing
    )
    
    video_config = VideoConfig(
        fps=fps,
        keyframe_interval=keyframe_interval
    )
    
    encoder = MVEncoder(block_config, video_config)
    return encoder.encode(input_path, output_path, compress, use_rs, verbose)


if __name__ == "__main__":
    # 簡單測試
    if len(sys.argv) < 3:
        print("Usage: python mv_encoder.py <input_file> <output.mp4>")
        sys.exit(1)
    
    input_file = sys.argv[1]
    output_file = sys.argv[2]
    
    stats = encode_file(input_file, output_file)
    print("\nStats:", stats)
