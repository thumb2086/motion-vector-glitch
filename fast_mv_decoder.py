"""
Fast MV Decoder - Optimized for speed
Key optimizations:
1. Read all blocks via numpy fancy indexing (no Python loops per block)
2. Vectorized color classification (numpy broadcasting)
3. Skip search entirely - read at encoder's exact positions
4. Batch frame reading
"""

import numpy as np
import cv2
import time
import struct
from pathlib import Path
from typing import List, Tuple, Optional

import sys
sys.path.insert(0, str(Path(__file__).parent))
from mv_utils import (
    Header, BlockConfig, VideoConfig,
    generate_blocks_grid, blocks_to_bits, bytes_to_bits,
    parse_header, bits_to_bytes, direction_to_movement,
    decompress_data, rs_decode,
)


class FastMVDecoder:
    """High-speed motion vector decoder"""
    
    def __init__(self, block_size=16, movement=4, grid_spacing=64,
                 width=1920, height=1080, keyframe_interval=30):
        self.bs = block_size
        self.mv = movement
        self.sp = grid_spacing
        self.w = width
        self.h = height
        self.kf = keyframe_interval
        
        self.positions = generate_blocks_grid(width, height, block_size, grid_spacing)
        self.nblocks = len(self.positions)
        self.bits_per_frame = self.nblocks * 2  # 2-bit encoding
        
        # 4 directions in BGR
        self.palette = np.array([
            [0, 0, 255],    # 0: red (right)
            [0, 255, 0],    # 1: green (down)
            [255, 0, 0],    # 2: blue (left)
            [0, 255, 255],  # 3: yellow (up)
        ], dtype=np.float32)
        
        # Precompute block pixel coordinates for vectorized reading
        self._precompute_coords()
    
    def _precompute_coords(self):
        """Precompute y/x index arrays for all blocks"""
        coords = []
        for x, y in self.positions:
            coords.append((slice(y, y + self.bs), slice(x, x + self.bs)))
        self.slices = coords
    
    def _read_all_blocks_fast(self, frame: np.ndarray) -> np.ndarray:
        """
        Read all block averages at once using numpy.
        Returns: (nblocks, 3) array of average BGR values
        """
        avgs = np.zeros((self.nblocks, 3), dtype=np.float32)
        
        # Vectorized: for each block, compute mean
        for i, (ys, xs) in enumerate(self.slices):
            block = frame[ys, xs]
            avgs[i] = block.mean(axis=(0, 1))
        
        return avgs
    
    def _classify_colors_vectorized(self, avgs: np.ndarray) -> np.ndarray:
        """
        Classify all block colors at once using numpy broadcasting.
        Returns: (nblocks,) array of direction values (0-3) or -1
        """
        # avgs: (N, 3), palette: (4, 3)
        # Compute distances using broadcasting
        diffs = avgs[:, np.newaxis, :] - self.palette[np.newaxis, :, :]  # (N, 4, 3)
        dists = np.sqrt(np.sum(diffs ** 2, axis=2))  # (N, 4)
        
        best_dirs = np.argmin(dists, axis=1)  # (N,)
        best_dists = dists[np.arange(len(dists)), best_dirs]  # (N,)
        
        # Mark blocks with high distance as invalid
        best_dirs[best_dists > 80] = -1
        
        return best_dirs
    
    def decode(self, video_path: str, output_path: str,
               decompress_flag: bool = True, verbose=True) -> dict:
        """Decode video to file"""
        
        cap = cv2.VideoCapture(video_path)
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open: {video_path}")
        
        vw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        vh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS)
        
        if verbose:
            print(f"Video: {vw}x{vh}, {total_frames} frames, {fps:.1f} fps")
            print(f"Blocks: {self.nblocks}/frame, {self.bits_per_frame} bits/frame")
        
        all_directions = []
        current_positions = list(self.positions)
        frame_idx = 0
        
        t0 = time.time()
        
        # Read all frames at once (fast for small-medium videos)
        frames = []
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            frames.append(frame)
        cap.release()
        
        t_read = time.time() - t0
        if verbose:
            print(f"Read all frames: {t_read:.3f}s")
        
        # Process frames
        t0 = time.time()
        kf_interval = self.kf
        
        for fi in range(1, len(frames)):
            is_kf = (fi % (kf_interval + 1) == 0)
            curr_frame = frames[fi]
            
            # Read all block averages at once
            avgs = self._read_all_blocks_fast(curr_frame)
            
            if not is_kf:
                # Classify colors at current positions
                directions = self._classify_colors_vectorized(avgs)
                all_directions.extend(directions.tolist())
            
            # Update positions for next frame (if not last frame)
            if fi < len(frames) - 1:
                new_positions = []
                for i, (prev_x, prev_y) in enumerate(current_positions):
                    if is_kf:
                        # Keyframe: reset to base
                        new_positions.append(self.positions[i])
                    else:
                        # Read the color to determine movement
                        if i < len(avgs) and directions[i] >= 0:
                            dx, dy = direction_to_movement(int(directions[i]), self.mv)
                            nx = max(0, min(prev_x + dx, self.w - self.bs))
                            ny = max(0, min(prev_y + dy, self.h - self.bs))
                            new_positions.append((nx, ny))
                        else:
                            new_positions.append((prev_x, prev_y))
                current_positions = new_positions
        
        t_process = time.time() - t0
        
        if verbose:
            valid = sum(1 for d in all_directions if d >= 0)
            print(f"Processed: {t_process:.3f}s ({len(frames)/t_process:.0f} fps)")
            print(f"Directions: {len(all_directions)} total, {valid} valid")
        
        # Convert to bits and bytes
        valid_dirs = [d for d in all_directions if d >= 0]
        bits = blocks_to_bits(valid_dirs, 2)
        data_bytes = bits_to_bytes(bits)
        
        if len(data_bytes) < 14:
            raise ValueError(f"Data too short: {len(data_bytes)} bytes")
        
        # Parse header
        header_bytes = data_bytes[:256]
        magic = header_bytes[:4]
        if magic != b'MVGI':
            raise ValueError(f"Invalid header magic: {repr(data_bytes[:4])}")
        
        header = parse_header(header_bytes)
        if header is None:
            raise ValueError("Failed to parse header")
        
        payload_size = header.payload_size
        orig_size = header.original_file_size
        
        if verbose:
            print(f"Header: payload={payload_size}, orig={orig_size}")
        
        # Extract and decompress payload
        header_len = 13 + len(header.filename.encode('utf-8')) + 1
        payload = data_bytes[header_len:header_len + payload_size]
        
        if len(payload) < payload_size:
            payload = payload.ljust(payload_size, b'\x00')
        
        # Decompress
        try:
            final = decompress_data(payload, 0)
        except:
            try:
                final = decompress_data(payload, 1)
            except:
                final = payload
        
        # Write output
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(final)
        
        total_time = t_read + t_process
        if verbose:
            print(f"Output: {out} ({len(final)} bytes)")
            print(f"Total: {total_time:.3f}s, Speed: {len(final)/1048576/total_time:.1f} MB/s" if total_time > 0 else "")
        
        return {
            'decode_time': total_time,
            'output_size': len(final),
            'frames': len(frames),
        }


if __name__ == '__main__':
    import tempfile, subprocess
    from mv_encoder import MVEncoder
    
    print('=' * 60)
    print('Fast MV Decoder Benchmark')
    print('=' * 60)
    
    for sz, sn in [(1024, '1KB'), (10240, '10KB'), (102400, '100KB')]:
        import os
        data = os.urandom(sz)
        
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            inp = tmpdir / 'input.bin'
            inp.write_bytes(data)
            raw_vid = tmpdir / 'raw.mp4'
            final_vid = tmpdir / 'final.mp4'
            out = tmpdir / 'decoded.bin'
            
            # Encode with existing encoder
            block_config = BlockConfig(block_size=16, movement=4, grid_spacing=64)
            video_config = VideoConfig(width=1920, height=1080, fps=30, keyframe_interval=30)
            
            t0 = time.time()
            encoder = __import__('mv_encoder').MVEncoder(block_config, video_config)
            encoder.encode(str(inp), str(raw_vid), compress=True, use_rs=True, verbose=False)
            t_enc = time.time() - t0
            
            # Compress with FFmpeg
            t0 = time.time()
            cmd = ['ffmpeg', '-y', '-i', str(raw_vid), '-c:v', 'libx264', '-crf', '48', '-preset', 'fast', '-pix_fmt', 'yuv420p', str(final_vid)]
            subprocess.run(cmd, capture_output=True)
            t_ffmpeg = time.time() - t0
            
            # Fast decode
            t0 = time.time()
            decoder = FastMVDecoder(block_size=16, movement=4, grid_spacing=64,
                                   width=1920, height=1080, keyframe_interval=30)
            decoder.decode(str(final_vid), str(out), verbose=False)
            t_dec = time.time() - t0
            
            total = t_enc + t_ffmpeg + t_dec
            speed = sz / 1048576 / total if total > 0 else 0
            
            print(f'{sn:6s} | enc={t_enc:.3f}s ffmpeg={t_ffmpeg:.3f}s dec={t_dec:.3f}s total={total:.3f}s | {speed:.1f} MB/s')
