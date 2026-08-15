import sys, os, tempfile
sys.path.insert(0, r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
from pathlib import Path
from ultra_codec import encode_file, decode_file

# 找檔案
base = Path(r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
vids = list(base.rglob('*.mp4'))
target = None
for f in vids:
    if '多蓋電廠' in f.name or '高壓800V' in f.name:
        target = f
        break

if target:
    print('Found:', target.name)
    with tempfile.TemporaryDirectory() as t:
        tmp = Path(t)
        vid = tmp / 'encoded.mp4'
        out = tmp / 'decoded.bin'
        
        from ultra_codec import encode_file, decode_file
        
        er = encode_file(target, str(tmp / 'encoded.mp4'), 1920, 1080, 30, 28, True, verbose=True)
        
        dr = decode_file(tmp / 'encoded.mp4', tmp / 'decoded.bin', verbose=True)
        
        decoded = Path(tmp / 'decoded.bin').read_bytes()
        orig = target.read_bytes()
        match = decoded == orig
        
        print('Input: {:.1f}MB'.format(os.path.getsize(target)/1048576))
        print('Video: {:.1f}MB ratio={:.2f}x'.format(er['video_size']/1048576, er['ratio']))
        print('Encode: {:.1f}MB/s Decode: {:.1f}MB/s'.format(er['throughput'], dr['throughput']))
        print('Match:', match)