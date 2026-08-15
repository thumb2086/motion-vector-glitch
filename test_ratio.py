import tempfile, sys, subprocess, os, random
sys.path.insert(0, r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
from pathlib import Path
from mv_encoder import MVEncoder
from mv_utils import *

print('Realistic Expansion Ratio Test')
print('=' * 70)

random.seed(42)

test_cases = [
    ('Text (English)', b'The quick brown fox jumps over the lazy dog. ' * 500),
    ('Text (Chinese)', '測試中文文字資料的壓縮效果。'.encode('utf-8') * 200),
    ('Low entropy', b'AAAA' * 256),
    ('Medium entropy', bytes(range(64)) * 16),
    ('High entropy', bytes(random.getrandbits(8) for _ in range(1024))),
]

with tempfile.TemporaryDirectory() as tmpdir:
    tmpdir = Path(tmpdir)
    
    for name, test_data in test_cases:
        input_file = tmpdir / 'test.bin'
        input_file.write_bytes(test_data)
        temp_video = tmpdir / 'temp.mp4'
        final_video = tmpdir / 'final.mp4'
        
        block_config = BlockConfig(block_size=16, movement=4, grid_spacing=64)
        video_config = VideoConfig(width=640, height=480, fps=10, keyframe_interval=10)
        
        encoder = MVEncoder(block_config, video_config)
        encoder.encode(str(input_file), str(temp_video), compress=True, use_rs=True, verbose=False)
        
        cmd = ['ffmpeg', '-y', '-i', str(temp_video), '-c:v', 'libx264', '-crf', '48', '-preset', 'veryslow', '-pix_fmt', 'yuv420p', '-tune', 'stillimage', str(final_video)]
        subprocess.run(cmd, capture_output=True)
        
        temp_size = Path(str(temp_video)).stat().st_size
        final_size = Path(str(final_video)).stat().st_size
        
        orig_kb = len(test_data) / 1024
        temp_ratio = temp_size / len(test_data)
        final_ratio = final_size / len(test_data)
        
        print(f'{name:25s} | {orig_kb:6.1f}KB | mp4v={temp_ratio:6.2f}x | H264={final_ratio:6.2f}x')
