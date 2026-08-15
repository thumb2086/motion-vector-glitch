import sys, os, tempfile, time
sys.path.insert(0, r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
from pathlib import Path
from yt_codec import YTEncoder, YTDecoder

print('=' * 70)
print('YOUTUBE-SAFE CODEC - FINAL BENCHMARK')
print('=' * 70)

sizes = [(256, '256B'), (1024, '1KB'), (4096, '4KB'), (10240, '10KB')]

for sz, sn in sizes:
    data = os.urandom(sz)
    
    for w, h, label in [(640, 480, '640p'), (1920, 1080, '1080p')]:
        with tempfile.TemporaryDirectory() as tmpdir:
            tmpdir = Path(tmpdir)
            vid = tmpdir / 'test.mp4'
            out = tmpdir / 'out.bin'
            
            enc = YTEncoder(w, h, block_size=16, grid_spacing=32)
            er = enc.encode(data, str(vid), fps=30, crf=28, verbose=False)
            
            dec = YTDecoder(w, h, block_size=16, grid_spacing=32)
            dr = dec.decode(str(vid), str(out), verbose=False)
            
            decoded = out.read_bytes()
            match = decoded == data
            
            ratio = er['ratio']
            t_enc = er['encode_time']
            t_dec = dr['decode_time']
            
            print(f'{sn:6s} {label:6s} | ratio={ratio:5.2f}x | enc={t_enc:.3f}s dec={t_dec:.3f}s | match={match}')
    print()
