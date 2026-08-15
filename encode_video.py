import sys, os
sys.path.insert(0, r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
from pathlib import Path
from ultra_codec import encode_file

base = Path(r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室')
vid_files = list(base.rglob('*.mp4'))

for f in vid_files:
    if '多蓋電廠' in f.name or '高壓800V' in f.name:
        print(f'Found: {f}')
        v = Path(r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\output_test.mp4')
        from ultra_codec import encode_file
        er = encode_file(f, f, 1920, 1080, 30, 28, True, verbose=True)
        size_in = f.stat().st_size / 1048576
        size_out = Path(r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\output_test.mp4').stat().st_size / 1048576
        print(f'Done! ratio={er["ratio"]:.2f}x size_in={size_in:.1f}MB -> video={size_out:.1f}MB')
        break
else:
    print('No matching file found')
    for f in base.rglob('*.mp4'):
        print(f'  {f.name[:80]}')