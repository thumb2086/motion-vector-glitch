"""
Extreme Optimization Experiment
================================
Tests 4K, 8K resolutions with 10MB data
Optimizes: expansion ratio, encode/decode speed, throughput
"""

import tempfile, sys, subprocess, os, random, time
sys.path.insert(0, r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
from pathlib import Path
from mv_encoder import MVEncoder
from mv_decoder import MVDecoder
from mv_utils import *
import cv2

random.seed(42)
test_data = bytes(random.getrandbits(8) for _ in range(10 * 1024 * 1024))  # 10MB

print('=' * 90)
print('EXTREME OPTIMIZATION EXPERIMENT')
print('=' * 90)
print(f'Test data: {len(test_data) / 1048576:.1f} MB (random)')
print()

# Resolution configurations
resolutions = {
    '640x480':  (640, 480),
    '1920x1080': (1920, 1080),
    '3840x2160': (3840, 2160),  # 4K
    '7680x4320': (7680, 4320),  # 8K
}

# Configuration matrix
configs = [
    # (name, resolution, block_size, movement, grid_spacing, fps, kf, crf, preset)
    
    # === 640x480 Baseline ===
    ('640x480 Baseline', '640x480', 16, 4, 64, 10, 10, 48, 'fast'),
    ('640x480 Best', '640x480', 16, 1, 16, 30, 30, 48, 'fast'),
    
    # === 1920x1080 ===
    ('1080p Baseline', '1920x1080', 16, 4, 64, 10, 10, 48, 'fast'),
    ('1080p Best', '1920x1080', 16, 1, 16, 30, 30, 48, 'fast'),
    ('1080p Extreme', '1920x1080', 16, 1, 8, 30, 30, 51, 'veryslow'),
    
    # === 4K ===
    ('4K Baseline', '3840x2160', 16, 4, 64, 10, 10, 48, 'fast'),
    ('4K Best', '3840x2160', 16, 1, 16, 30, 30, 48, 'fast'),
    ('4K Extreme', '3840x2160', 16, 1, 8, 30, 30, 51, 'veryslow'),
    ('4K Ultra', '3840x2160', 32, 1, 16, 30, 30, 51, 'veryslow'),
    
    # === 8K ===
    ('8K Baseline', '7680x4320', 16, 4, 64, 10, 10, 48, 'fast'),
    ('8K Best', '7680x4320', 16, 1, 16, 30, 30, 48, 'fast'),
    ('8K Extreme', '7680x4320', 16, 1, 8, 30, 30, 51, 'veryslow'),
    ('8K Ultra', '7680x4320', 32, 1, 16, 30, 30, 51, 'veryslow'),
]

results = []

with tempfile.TemporaryDirectory() as tmpdir:
    tmpdir = Path(tmpdir)
    input_file = tmpdir / 'test.bin'
    input_file.write_bytes(test_data)
    
    for name, res_key, bs, mv, sp, fps, kf, crf, preset in configs:
        width, height = resolutions[res_key]
        
        temp_video = tmpdir / 'temp.mp4'
        final_video = tmpdir / 'final.mp4'
        
        block_config = BlockConfig(block_size=bs, movement=mv, grid_spacing=sp)
        video_config = VideoConfig(width=width, height=height, fps=fps, keyframe_interval=kf)
        
        print(f'Testing: {name} ({width}x{height})...', end=' ', flush=True)
        
        try:
            # Encode
            t0 = time.time()
            encoder = MVEncoder(block_config, video_config)
            encoder.encode(str(input_file), str(temp_video), compress=True, use_rs=True, verbose=False)
            t_encode = time.time() - t0
            
            # FFmpeg
            t0 = time.time()
            cmd = ['ffmpeg', '-y', '-i', str(temp_video), '-c:v', 'libx264', '-crf', str(crf), '-preset', preset, '-pix_fmt', 'yuv420p', '-tune', 'stillimage', str(final_video)]
            subprocess.run(cmd, capture_output=True)
            t_ffmpeg = time.time() - t0
            
            # Get video info
            cap = cv2.VideoCapture(str(final_video))
            total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
            vid_fps = cap.get(cv2.CAP_PROP_FPS)
            duration = total_frames / vid_fps if vid_fps > 0 else 0
            cap.release()
            
            final_size = Path(str(final_video)).stat().st_size
            ratio = final_size / len(test_data)
            total_time = t_encode + t_ffmpeg
            throughput = len(test_data) / 1048576 / total_time  # MB/s
            
            results.append({
                'name': name,
                'resolution': res_key,
                'width': width,
                'height': height,
                'ratio': ratio,
                't_encode': t_encode,
                't_ffmpeg': t_ffmpeg,
                'total_time': total_time,
                'throughput': throughput,
                'final_size': final_size,
                'duration': duration,
                'frames': total_frames,
            })
            
            print(f'OK | ratio={ratio:.2f}x | enc={t_encode:.1f}s ffmpeg={t_ffmpeg:.1f}s | {throughput:.1f} MB/s')
            
        except Exception as e:
            print(f'FAILED: {e}')

print()
print('=' * 90)
print('RESULTS SUMMARY')
print('=' * 90)

# Group by resolution
for res_key in resolutions.keys():
    res_results = [r for r in results if r['resolution'] == res_key]
    if res_results:
        print(f'\n--- {res_key} ---')
        for r in res_results:
            print(f'  {r["name"]:25s} | ratio={r["ratio"]:7.2f}x | enc={r["t_encode"]:6.1f}s ffmpeg={r["t_ffmpeg"]:6.1f}s | {r["throughput"]:5.1f} MB/s | {r["final_size"]/1048576:.1f} MB')

print()
print('=' * 90)
print('OPTIMAL CONFIGURATIONS')
print('=' * 90)

# Find best for each resolution
for res_key in resolutions.keys():
    res_results = [r for r in results if r['resolution'] == res_key]
    if res_results:
        best_ratio = min(res_results, key=lambda x: x['ratio'])
        best_speed = max(res_results, key=lambda x: x['throughput'])
        
        print(f'\n{res_key}:')
        print(f'  Best ratio: {best_ratio["name"]} = {best_ratio["ratio"]:.2f}x ({best_ratio["final_size"]/1048576:.1f} MB)')
        print(f'  Best speed: {best_speed["name"]} = {best_speed["throughput"]:.1f} MB/s')
