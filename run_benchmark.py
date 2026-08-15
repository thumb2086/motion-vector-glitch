import sys, os, tempfile
sys.path.insert(0, r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
from pathlib import Path
from fast_codec import FastEncoder, FastDecoder

print('=' * 90)
print('FAST CODEC BENCHMARK - Pixel-level encoding')
print('=' * 90)

sizes = [(1024, '1KB'), (10240, '10KB'), (102400, '100KB'), (1048576, '1MB'), (10485760, '10MB')]

for sz, sn in sizes:
    data = os.urandom(sz)

    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        vid = tmpdir / 'output.mp4'
        out = tmpdir / 'decoded.bin'

        for w, h, label in [(640, 480, '640p'), (1920, 1080, '1080p'), (3840, 2160, '4K')]:
            enc = FastEncoder(w, h)
            er = enc.encode(data, str(vid), fps=30, verbose=False)

            dec = FastDecoder(w, h)
            dr = dec.decode(str(vid), str(out), verbose=False)

            decoded = out.read_bytes()
            match = decoded == data

            enc_speed = sz / 1048576 / er['encode_time'] if er['encode_time'] > 0 else 0
            dec_speed = sz / 1048576 / dr['decode_time'] if dr['decode_time'] > 0 else 0
            ratio = er['ratio']
            frames = er['frames']

            print(f'{sn:6s} {label:6s} | ratio={ratio:6.2f}x | enc={enc_speed:7.1f} MB/s dec={dec_speed:7.1f} MB/s | {frames:4d}f | match={match}')

    print()
