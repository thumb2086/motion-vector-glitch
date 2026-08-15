import sys, os, tempfile, time
sys.path.insert(0, r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
from pathlib import Path
from yt_codec import YTEncoder, YTDecoder

print('=' * 70)
print('YOUTUBE-SAFE CODEC - FULL BENCHMARK (up to 10MB)')
print('=' * 70)

sizes = [(256, '256B'), (1024, '1KB'), (10240, '10KB'), (102400, '100KB'), (1048576, '1MB'), (10485760, '10MB')]

for sz, sn in sizes:
    data = os.urandom(sz)
    
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        vid = tmpdir / 'test.mp4'
        out = tmpdir / 'out.bin'
        
        enc = YTEncoder(1920, 1080, block_size=16, grid_spacing=32)
        t0 = time.time()
        er = enc.encode(data, str(vid), fps=30, crf=28, verbose=False)
        t_enc = time.time() - t0
        
        dec = YTDecoder(1920, 1080, block_size=16, grid_spacing=32)
        t0 = time.time()
        dr = dec.decode(str(vid), str(out), verbose=False)
        t_dec = time.time() - t0
        
        decoded = out.read_bytes()
        match = decoded == data
        total = t_enc + t_dec
        speed = sz / 1024 / total if total > 0 else 0
        
        video_mb = os.path.getsize(str(vid)) / 1048576
        
        print(f'{sn:6s} | ratio={er["ratio"]:6.2f}x | {video_mb:7.2f}MB video | enc={t_enc:.3f}s dec={t_dec:.3f}s total={total:.3f}s | {speed:8.1f}KB/s | match={match}')

print()
print('Done!')
