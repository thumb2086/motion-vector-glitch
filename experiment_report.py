"""
Motion Vector Storage - Complete Experiment Report
===================================================
Tests expansion ratio, encode/decode speed, and transmission speed
across various configurations to find optimal balance.
"""

import tempfile, sys, subprocess, os, random, time, json
sys.path.insert(0, r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
from pathlib import Path
from mv_encoder import MVEncoder
from mv_decoder import MVDecoder
from mv_utils import *
import cv2

random.seed(42)

print('=' * 80)
print('MOTION VECTOR STORAGE - COMPLETE EXPERIMENT REPORT')
print('=' * 80)

# Test data: 1KB random (high entropy)
test_data = bytes(random.getrandbits(8) for _ in range(1024))

# Configuration matrix
configs = [
    # (name, block_size, movement, grid_spacing, fps, kf_interval, crf, preset)
    # === Baseline ===
    ('A1: Baseline',           16, 4, 64, 10, 10, 48, 'fast'),
    
    # === Movement optimization ===
    ('B1: mv=2',               16, 2, 64, 10, 10, 48, 'fast'),
    ('B2: mv=1',               16, 1, 64, 10, 10, 48, 'fast'),
    ('B3: mv=1 sp=32',         16, 1, 32, 10, 10, 48, 'fast'),
    ('B4: mv=1 sp=16',         16, 1, 16, 10, 10, 48, 'fast'),
    
    # === CRF optimization ===
    ('C1: CRF=51',             16, 4, 64, 10, 10, 51, 'fast'),
    ('C2: mv=1 CRF=51',        16, 1, 64, 10, 10, 51, 'fast'),
    ('C3: mv=1 sp=16 CRF=51',  16, 1, 16, 10, 10, 51, 'fast'),
    ('C4: mv=1 sp=8 CRF=51',   16, 1, 8, 10, 10, 51, 'fast'),
    
    # === Preset optimization ===
    ('D1: veryslow',           16, 4, 64, 10, 10, 48, 'veryslow'),
    ('D2: mv=1 veryslow',      16, 1, 64, 10, 10, 48, 'veryslow'),
    ('D3: mv=1 sp=16 veryslow',16, 1, 16, 10, 10, 48, 'veryslow'),
    
    # === FPS optimization ===
    ('E1: 30fps',              16, 4, 64, 30, 30, 48, 'fast'),
    ('E2: mv=1 30fps',         16, 1, 64, 30, 30, 48, 'fast'),
    ('E3: mv=1 sp=16 30fps',   16, 1, 16, 30, 30, 48, 'fast'),
    
    # === Best candidates ===
    ('F1: Best ratio',         16, 1, 8, 10, 10, 51, 'veryslow'),
    ('F2: Best speed',         16, 4, 64, 30, 30, 48, 'ultrafast'),
    ('F3: Best balance',       16, 2, 32, 30, 30, 48, 'fast'),
    ('F4: Balanced mv=1',      16, 1, 32, 30, 30, 48, 'fast'),
]

results = []

with tempfile.TemporaryDirectory() as tmpdir:
    tmpdir = Path(tmpdir)
    input_file = tmpdir / 'test.bin'
    input_file.write_bytes(test_data)
    
    for name, bs, mv, sp, fps, kf, crf, preset in configs:
        temp_video = tmpdir / 'temp.mp4'
        final_video = tmpdir / 'final.mp4'
        output_dir = tmpdir / 'decoded'
        if output_dir.exists():
            import shutil
            shutil.rmtree(output_dir)
        output_dir.mkdir()
        
        block_config = BlockConfig(block_size=bs, movement=mv, grid_spacing=sp)
        video_config = VideoConfig(width=640, height=480, fps=fps, keyframe_interval=kf)
        
        # === Encode ===
        t0 = time.time()
        encoder = MVEncoder(block_config, video_config)
        encoder.encode(str(input_file), str(temp_video), compress=True, use_rs=True, verbose=False)
        t_encode = time.time() - t0
        
        # === FFmpeg compress ===
        t0 = time.time()
        cmd = ['ffmpeg', '-y', '-i', str(temp_video), '-c:v', 'libx264', '-crf', str(crf), '-preset', preset, '-pix_fmt', 'yuv420p', '-tune', 'stillimage', str(final_video)]
        subprocess.run(cmd, capture_output=True)
        t_ffmpeg = time.time() - t0
        
        # === Decode ===
        t0 = time.time()
        decoder = MVDecoder(block_config, video_config)
        try:
            decode_stats = decoder.decode(str(final_video), str(output_dir), decompress=True, use_rs=True, verbose=False)
            output_file = Path(decode_stats['output_file'])
            decoded_data = output_file.read_bytes()
            match = decoded_data == test_data
        except Exception as e:
            match = False
        t_decode = time.time() - t0
        
        # === Metrics ===
        final_size = Path(str(final_video)).stat().st_size
        ratio = final_size / len(test_data)
        total_time = t_encode + t_ffmpeg + t_decode
        throughput = len(test_data) / 1024 / total_time  # KB/s
        
        results.append({
            'name': name,
            'ratio': ratio,
            't_encode': t_encode,
            't_ffmpeg': t_ffmpeg,
            't_decode': t_decode,
            'total_time': total_time,
            'throughput': throughput,
            'match': match,
            'final_size': final_size,
        })
        
        print(f'{name:30s} | ratio={ratio:6.2f}x | enc={t_encode:.3f}s ffmpeg={t_ffmpeg:.3f}s dec={t_decode:.3f}s | total={total_time:.3f}s | {throughput:6.1f} KB/s | match={match}')

print()
print('=' * 80)
print('ANALYSIS')
print('=' * 80)

# Find best for each metric
best_ratio = min(results, key=lambda x: x['ratio'])
best_speed = max(results, key=lambda x: x['throughput'])
best_decode = min(results, key=lambda x: x['t_decode'])
best_balance = min(results, key=lambda x: x['ratio'] * x['total_time'])

print(f'Best expansion ratio: {best_ratio["name"]} = {best_ratio["ratio"]:.2f}x')
print(f'Best throughput:      {best_speed["name"]} = {best_speed["throughput"]:.1f} KB/s')
print(f'Best decode speed:    {best_decode["name"]} = {best_decode["t_decode"]:.3f}s')
print(f'Best balance:         {best_balance["name"]} = ratio={best_balance["ratio"]:.2f}x, speed={best_balance["throughput"]:.1f} KB/s')
