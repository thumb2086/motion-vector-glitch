"""
光流/運動向量解碼器 v6 - 簡化版

直接在預期位置讀取顏色，不搜尋。
快速且準確。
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
    generate_blocks_grid,
    blocks_to_bits, bytes_to_bits,
    parse_header, bits_to_bytes,
    rs_decode, decompress_data,
    direction_to_movement,
    DEFAULT_BLOCK_SIZE, DEFAULT_MOVEMENT, DEFAULT_GRID_SPACING,
    DEFAULT_KF_INTERVAL, DEFAULT_FPS
)


class MVDecoder:
    """運動向量解碼器 (簡化版)"""
    
    def __init__(self,
                 block_config: Optional[BlockConfig] = None,
                 video_config: Optional[VideoConfig] = None):
        self.block_cfg = block_config or BlockConfig()
        self.video_cfg = video_config or VideoConfig()
        
        self.block_positions = generate_blocks_grid(
            self.video_cfg.width,
            self.video_cfg.height,
            self.block_cfg.block_size,
            self.block_cfg.grid_spacing
        )
        self.num_blocks = len(self.block_positions)
        self.bits_per_frame = self.num_blocks * self.block_cfg.bits_per_block
        
        # 方向 → 顏色映射 (BGR)
        self.direction_colors = np.array([
            [0, 0, 255],    # 紅 (右)
            [0, 255, 0],    # 綠 (下)
            [255, 0, 0],    # 藍 (左)
            [0, 255, 255],  # 黃 (上)
        ], dtype=np.float64)
        
    def _detect_color_at_position(self,
                                  frame: np.ndarray,
                                  x: int,
                                  y: int,
                                  block_size: int) -> Optional[int]:
        """在指定位置偵測方塊顏色"""
        height, width = frame.shape[:2]
        
        if x < 0 or y < 0 or x + block_size > width or y + block_size > height:
            return None
        
        block = frame[y:y+block_size, x:x+block_size].astype(np.float64)
        avg = np.mean(block, axis=(0, 1))
        
        dists = np.linalg.norm(self.direction_colors - avg, axis=1)
        best_dir = int(np.argmin(dists))
        
        if dists[best_dir] > 80:
            return None
        
        return best_dir
    
    def decode(self,
               input_path: str,
               output_path: str,
               decompress: bool = True,
               use_rs: bool = True,
               verbose: bool = True) -> dict:
        input_path = Path(input_path)
        output_path = Path(output_path)
        
        if not input_path.exists():
            raise FileNotFoundError(f"Input video not found: {input_path}")
        
        cap = cv2.VideoCapture(str(input_path))
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open video: {input_path}")
        
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        
        if verbose:
            width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
            height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
            print(f"Video: {width}x{height}, {fps} fps, {total_frames} frames")
        
        frames = []
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frames.append(frame)
        cap.release()
        
        if len(frames) < 2:
            raise ValueError("Video has less than 2 frames")
        
        # 解碼
        all_directions = []
        current_positions = list(self.block_positions)
        kf_interval = self.video_cfg.keyframe_interval
        block_size = self.block_cfg.block_size
        movement = self.block_cfg.movement
        
        for frame_idx in tqdm(range(1, len(frames)), desc="Decoding", disable=not verbose):
            is_kf = (frame_idx % (kf_interval + 1) == 0)
            curr_frame = frames[frame_idx]
            
            new_positions = []
            directions = []
            
            for i, (prev_x, prev_y) in enumerate(current_positions):
                if is_kf:
                    # Keyframe: 搜尋基準位置附近
                    base_x, base_y = self.block_positions[i]
                    search_positions = [
                        (base_x + dx, base_y + dy)
                        for dy in range(-movement-1, movement+2)
                        for dx in range(-movement-1, movement+2)
                    ]
                else:
                    # Data frame: 在前一幀位置附近搜尋
                    search_positions = [
                        (prev_x + dx, prev_y + dy)
                        for dy in range(-movement-1, movement+2)
                        for dx in range(-movement-1, movement+2)
                    ]
                
                # 搜尋最佳位置
                best_pos = None
                best_score = -1
                
                for sx, sy in search_positions:
                    if sx < 0 or sy < 0 or sx + block_size > self.video_cfg.width or sy + block_size > self.video_cfg.height:
                        continue
                    
                    block = curr_frame[sy:sy+block_size, sx:sx+block_size].astype(np.float64)
                    avg = np.mean(block, axis=(0, 1))
                    bg_diff = np.linalg.norm(avg - 40.0)
                    
                    if bg_diff > best_score:
                        best_score = bg_diff
                        best_pos = (sx, sy)
                
                if best_pos is None or best_score < 30:
                    new_positions.append((prev_x, prev_y) if not is_kf else self.block_positions[i])
                    directions.append(None)
                else:
                    new_positions.append(best_pos)
                    
                    if is_kf:
                        directions.append(None)
                    else:
                        direction = self._detect_color_at_position(curr_frame, best_pos[0], best_pos[1], block_size)
                        directions.append(direction)
            
            if not is_kf:
                all_directions.extend(directions)
            
            current_positions = new_positions
        
        valid_directions = [d for d in all_directions if d is not None]
        
        if verbose:
            print(f"\nValid directions: {len(valid_directions)} / {len(all_directions)}")
        
        bits = blocks_to_bits(valid_directions, self.block_cfg.bits_per_block)
        data_bytes = bits_to_bytes(bits)
        
        if len(data_bytes) < 13:
            raise ValueError("Data too short to contain header")
        
        header = parse_header(data_bytes[:256])
        if header is None:
            raise ValueError("Invalid header")
        
        if verbose:
            print(f"Header: {header.filename}, {header.payload_size} bytes")
        
        header_len = 13 + len(header.filename.encode('utf-8')) + 1
        payload = data_bytes[header_len:header_len + header.payload_size]
        
        if len(payload) < header.payload_size:
            payload = payload.ljust(header.payload_size, b'\x00')
        
        if use_rs:
            decoded_data = rs_decode(payload, self.block_cfg.bits_per_block)
        else:
            decoded_data = payload
        
        if decompress:
            try:
                final_data = decompress_data(decoded_data, 0)
            except Exception:
                try:
                    final_data = decompress_data(decoded_data, 1)
                except Exception:
                    final_data = decoded_data
        else:
            final_data = decoded_data
        
        if output_path.is_dir():
            safe_filename = "".join(c for c in header.filename if c.isalnum() or c in '._- ')
            if not safe_filename:
                safe_filename = "decoded_output.bin"
            output_file = output_path / safe_filename
        else:
            output_file = output_path
            output_file.parent.mkdir(parents=True, exist_ok=True)
        
        output_file.write_bytes(final_data)
        
        if verbose:
            print(f"Output: {output_file} ({len(final_data)} bytes)")
        
        return {
            "input_video": str(input_path),
            "output_file": str(output_file),
            "total_frames": len(frames),
            "decoded_size": len(final_data),
            "duration_seconds": len(frames) / fps if fps > 0 else 0,
        }


def decode_file(input_path, output_path, block_size=DEFAULT_BLOCK_SIZE,
                movement=DEFAULT_MOVEMENT, grid_spacing=DEFAULT_GRID_SPACING,
                keyframe_interval=DEFAULT_KF_INTERVAL, decompress=True,
                use_rs=True, verbose=True):
    block_config = BlockConfig(block_size=block_size, movement=movement, grid_spacing=grid_spacing)
    video_config = VideoConfig(keyframe_interval=keyframe_interval)
    decoder = MVDecoder(block_config, video_config)
    return decoder.decode(input_path, output_path, decompress, use_rs, verbose)


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print("Usage: python mv_decoder.py <input.mp4> <output_dir>")
        sys.exit(1)
    decode_file(sys.argv[1], sys.argv[2])
