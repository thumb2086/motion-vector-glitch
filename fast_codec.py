"""
Fast Codec V2 - Block-level pixel encoding
Each 4x4 pixel block = 1 bit (dark=0, bright=255).
Survives H.264 compression thanks to block averaging.
Throughput = (W/4) * (H/4) * fps / 8 bytes/s
  640x480  @ 30fps = 0.43 MB/s
  1080p    @ 30fps = 1.14 MB/s
  4K       @ 30fps = 4.58 MB/s
  8K       @ 30fps = 18.3 MB/s

BUT: with 3 channels (RGB) + 2 bits each (4 levels):
  4K @ 30fps = 4.58 * 6 = 27.5 MB/s
"""

import numpy as np
import cv2
import subprocess
import time
import os
import struct
from pathlib import Path


def _compress(data):
    import zlib
    c = zlib.compress(data, 1)
    return (c, 0) if len(c) < len(data) else (data, 255)


def _decompress(data, flag):
    if flag == 0:
        import zlib
        return zlib.decompress(data)
    return data


class FastEncoder:
    """Block-level encoder: each BGR channel encodes 2 bits (4 levels)."""
    
    def __init__(self, width=1920, height=1080, block=4):
        self.w = width
        self.h = height
        self.b = block
        self.grid_w = width // block
        self.grid_h = height // block
        self.blocks_per_frame = self.grid_w * self.grid_h
        self.bits_per_frame = self.blocks_per_frame * 6  # 3 channels x 2 bits
        self.bytes_per_frame = self.bits_per_frame // 8
        # 4 levels: 0, 85, 170, 255
        self.levels = np.array([0, 85, 170, 255], dtype=np.uint8)
    
    def encode(self, data, output_path, fps=30, crf=48, preset='fast',
               use_nvenc=False, verbose=True):
        output_path = str(output_path)
        
        compressed, comp_flag = _compress(data)
        
        # Simple ECC: triple redundancy
        ecc = compressed + compressed + compressed
        
        # Header: magic(4) + ver(1) + comp(1) + comp_data_size(4) + orig_size(4) = 14
        header = struct.pack('<4sBBII', b'MVGV', 3, comp_flag, len(compressed), len(data))
        payload = header + ecc
        
        # Convert to bits
        raw_bytes = np.frombuffer(payload, dtype=np.uint8)
        bits = np.unpackbits(raw_bytes)
        
        # Pad
        pad = (self.bits_per_frame - len(bits) % self.bits_per_frame) % self.bits_per_frame
        bits = np.pad(bits, (0, pad_len := pad))
        
        nframes = len(bits) // self.bits_per_frame
        
        if verbose:
            t_bytes = self.bytes_per_frame * fps
            print(f"Data: {len(data):,} -> Compressed: {len(compressed):,} -> ECC: {len(ecc):,}")
            print(f"Frames: {nframes}, Duration: {nframes/fps:.1f}s")
            print(f"Throughput: {t_bytes/1048576:.1f} MB/s @ {fps}fps")
            print(f"Grid: {self.grid_w}x{self.grid_h} = {self.blocks_per_frame} blocks")
        
        fourcc = cv2.VideoWriter_fourcc(*'mp4v')
        out = cv2.VideoWriter(output_path + '.raw.mp4', fourcc, fps, (self.w, self.h))
        
        t0 = time.time()
        for fi in range(nframes):
            chunk = bits[fi * self.bits_per_frame:(fi + 1) * self.bits_per_frame]
            
            # Reshape: each group of 2 bits -> one of 4 levels per channel
            # chunk has blocks_per_frame * 6 bits
            # Reshape to (blocks_per_frame, 6), then split to 3 channels of 2 bits each
            block_bits = chunk.reshape(-1, 6)
            
            # 2 bits -> level index (0-3)
            ch0_idx = (block_bits[:, 0].astype(np.uint8) << 1) | block_bits[:, 1].astype(np.uint8)
            ch1_idx = (block_bits[:, 2].astype(np.uint8) << 1) | block_bits[:, 3].astype(np.uint8)
            ch2_idx = (block_bits[:, 4].astype(np.uint8) << 1) | block_bits[:, 5].astype(np.uint8)
            
            # Map to pixel values
            ch0 = self.levels[ch0_idx]
            ch1 = self.levels[ch1_idx]
            ch2 = self.levels[ch2_idx]
            
            # Build frame using numpy
            frame = np.zeros((self.grid_h, self.grid_w, 3), dtype=np.uint8)
            frame[:, :, 0] = ch0.reshape(self.grid_h, self.grid_w)
            frame[:, :, 1] = ch1.reshape(self.grid_h, self.grid_w)
            frame[:, :, 2] = ch2.reshape(self.grid_h, self.grid_w)
            
            # Upscale to full resolution (nearest neighbor preserves values)
            full_frame = cv2.resize(frame, (self.w, self.h), interpolation=cv2.INTER_NEAREST)
            
            out.write(full_frame)
        
        t_render = time.time() - t0
        out.release()
        
        if verbose:
            print(f"Render: {t_render:.3f}s ({nframes/t_render:.0f} fps)")
        
        # FFmpeg
        t0 = time.time()
        if use_nvenc:
            cmd = ['ffmpeg', '-y', '-i', output_path + '.raw.mp4',
                   '-c:v', 'h264_nvenc', '-rc', 'constqp', '-qp', str(crf),
                   '-preset', 'p4', '-pix_fmt', 'yuv420p', output_path]
        else:
            cmd = ['ffmpeg', '-y', '-i', output_path + '.raw.mp4',
                   '-c:v', 'libx264', '-crf', str(crf), '-preset', preset,
                   '-pix_fmt', 'yuv420p', output_path]
        subprocess.run(cmd, capture_output=True)
        t_ffmpeg = time.time() - t0
        
        try: os.remove(output_path + '.raw.mp4')
        except: pass
        
        video_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
        ratio = video_size / len(data) if len(data) > 0 else 0
        total = t_render + t_ffmpeg
        
        if verbose:
            print(f"FFmpeg: {t_ffmpeg:.3f}s")
            print(f"Video: {video_size/1048576:.2f} MB, Ratio: {ratio:.2f}x")
            print(f"Total: {total:.3f}s, Speed: {len(data)/1048576/total:.1f} MB/s")
        
        return {
            'ratio': ratio, 'encode_time': t_render, 'ffmpeg_time': t_ffmpeg,
            'total_time': total, 'throughput': len(data) / 1048576 / total,
            'video_size': video_size, 'frames': nframes,
        }


class FastDecoder:
    """Block-level decoder: read average color per block -> bits"""
    
    def __init__(self, width=1920, height=1080, block=4):
        self.w = width
        self.h = height
        self.b = block
        self.grid_w = width // block
        self.grid_h = height // block
        self.blocks_per_frame = self.grid_w * self.grid_h
        self.bits_per_frame = self.blocks_per_frame * 6
        # Level thresholds: 0->0, 85->1, 170->2, 255->3
        self.thresholds = np.array([42, 127, 212])  # midpoints
    
    def decode(self, video_path, output_path, decompress=True, verbose=True):
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            raise RuntimeError(f"Cannot open: {video_path}")
        
        vw = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        vh = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        
        all_bits = []
        
        t0 = time.time()
        while True:
            ret, frame = cap.read()
            if not ret:
                break
            
            # Downscale to grid by averaging blocks
            small = cv2.resize(frame, (self.grid_w, self.grid_h), interpolation=cv2.INTER_AREA)
            
            # Each channel -> 2 bits (0-3)
            for ch in range(3):
                channel = small[:, :, ch].astype(np.float32)
                # Quantize to 4 levels
                level = np.zeros_like(channel, dtype=np.uint8)
                level[channel >= 42] = 1
                level[channel >= 127] = 2
                level[channel >= 212] = 3
                
                # Extract 2 bits per level
                bit_hi = ((level >> 1) & 1).flatten()
                bit_lo = (level & 1).flatten()
                all_bits.append(bit_hi)
                all_bits.append(bit_lo)
        
        cap.release()
        t_read = time.time() - t0
        
        bits = np.concatenate(all_bits)
        
        # Pad to byte boundary
        pad = (8 - len(bits) % 8) % 8
        bits = np.pad(bits, (0, pad))
        
        nbytes = len(bits) // 8
        byte_vals = np.packbits(bits[:nbytes * 8].reshape(-1, 8))
        raw = bytes(byte_vals)
        
        # Parse header
        if len(raw) < 14:
            raise ValueError("Data too short")
        
        magic = raw[:4]
        if magic != b'MVGV':
            raise ValueError(f"Invalid header magic: {repr(magic)}")
        
        comp_flag = raw[4]
        comp_data_size = struct.unpack('<I', raw[5:9])[0]
        orig_size = struct.unpack('<I', raw[9:13])[0]
        
        # Extract payload
        payload = raw[13:13 + comp_data_size * 3]
        
        # Majority vote decode
        if len(payload) >= comp_data_size * 3:
            result = bytearray(comp_data_size)
            for i in range(comp_data_size):
                votes = [payload[i], payload[i + comp_data_size], payload[i + 2 * comp_data_size]]
                result[i] = max(set(votes), key=votes.count)
            compressed = bytes(result)
        else:
            compressed = payload[:comp_data_size]
        
        # Decompress
        if decompress:
            final = _decompress(compressed, comp_flag)
        else:
            final = compressed
        
        out = Path(output_path)
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(final)
        
        if verbose:
            print(f"Decoded: {len(final)} bytes in {t_read:.3f}s")
            if t_read > 0:
                print(f"Speed: {len(final)/1048576/t_read:.1f} MB/s")
        
        return {'decode_time': t_read, 'output_size': len(final), 'frames': total_frames}


def benchmark():
    import tempfile
    
    print('=' * 90)
    print('FAST CODEC V2 BENCHMARK - Block-level (4x4) encoding')
    print('=' * 90)
    
    sizes = [(1024, '1KB'), (10240, '10KB'), (102400, '100KB'), (1048576, '1MB'), (10485760, '10MB')]
    
    for sz, sn in sizes:
        data = os.urandom(sz)
        
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            vid = tmpdir / 'output.mp4'
            out = tmpdir / 'decoded.bin'
            
            for w, h, label in [(640, 480, '640p'), (1920, 1080, '1080p'), (3840, 2160, '4K')]:
                enc = FastEncoder(w, h, block=4)
                er = enc.encode(data, str(vid), fps=30, verbose=False)
                
                dec = FastDecoder(w, h, block=4)
                dr = dec.decode(str(vid), str(out), verbose=False)
                
                decoded = out.read_bytes()
                match = decoded == data
                
                enc_speed = sz / 1048576 / er['encode_time'] if er['encode_time'] > 0 else 0
                dec_speed = sz / 1048576 / dr['decode_time'] if dr['decode_time'] > 0 else 0
                
                print(f'{sn:6s} {label:6s} | ratio={er["ratio"]:6.2f}x | enc={enc_speed:7.1f} MB/s dec={dec_speed:7.1f} MB/s | match={match}')
        
        print()


if __name__ == '__main__':
    benchmark()
