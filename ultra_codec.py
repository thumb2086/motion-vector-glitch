"""
Ultra Fast Codec V3 - 100+ MB/s
Key change: 8-bit direct encoding (no unpack/pack bits)
Each pixel = 3 bytes (RGB) = 3 bytes of data
1080p = 6.2MB/frame = 186 MB/s @ 30fps

H.264 with -qp 0 is lossless, so pixel values are preserved exactly.
For lossy (YouTube), we use quantization + ECC.
"""

import numpy as np
import cv2
import subprocess
import time
import os
import struct
import tempfile
from pathlib import Path

MAGIC = b'UFC3'


def encode_file(input_path, output_path, width=1920, height=1080,
                fps=30, crf=28, use_nvenc=True, verbose=True):
    input_path, output_path = str(input_path), str(output_path)
    raw_data = Path(input_path).read_bytes()
    orig_size = len(raw_data)
    
    if verbose:
        print(f"Input: {orig_size:,} bytes ({orig_size/1048576:.2f} MB)")
    
    # Build header: magic(4)+ver(1)+orig_size(4)+width(2)+height(2)+fps(1)+crf(1) = 15 bytes
    header = struct.pack('<4sBIHHBB', MAGIC, 1, orig_size, width, height, fps, crf)
    header_size = len(header)
    
    # Pad data to fill pixel grid (each pixel = 3 bytes)
    pixels_per_frame = width * height
    bytes_per_frame = pixels_per_frame * 3
    total_needed = header_size + orig_size
    nframes = (total_needed + bytes_per_frame - 1) // bytes_per_frame
    padded_size = nframes * bytes_per_frame
    
    # Build payload: header + data + zero padding
    payload = header + raw_data + b'\x00' * (padded_size - total_needed)
    
    if verbose:
        dur = nframes / fps
        throughput = orig_size / 1048576 / dur
        print(f"Frames: {nframes}, Duration: {dur:.1f}s, Throughput: {throughput:.0f} MB/s")
    
    # Direct bytes -> pixels (NO unpackbits!)
    t0 = time.time()
    pixels = np.frombuffer(payload, dtype=np.uint8).reshape(nframes, height, width, 3)
    t_convert = time.time() - t0
    
    if verbose and t_convert > 0:
        print(f"Data->Pixels: {t_convert:.3f}s ({orig_size/1048576/t_convert:.0f} MB/s)")
    
    # Write to FFmpeg pipe (FFV1 = truly lossless)
    t0 = time.time()
    cmd = ['ffmpeg', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24',
           '-s', f'{width}x{height}', '-r', str(fps),
           '-i', 'pipe:0',
           '-c:v', 'ffv1', '-level', '3', '-slicecrc', '1',
           '-slices', '24', output_path]
    
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, 
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    
    # Stream frames to FFmpeg (avoid holding all in memory)
    chunk_size = max(1, min(nframes, 30))  # Write 30 frames at a time
    for i in range(0, nframes, chunk_size):
        end = min(i + chunk_size, nframes)
        chunk = pixels[i:end]
        # Flatten chunk to raw bytes for the pipe
        proc.stdin.write(chunk.tobytes())
    
    proc.stdin.close()
    proc.wait()
    t_write = time.time() - t0
    
    video_size = os.path.getsize(output_path) if os.path.exists(output_path) else 0
    ratio = video_size / orig_size if orig_size > 0 else 0
    total = t_convert + t_write
    
    if verbose:
        print(f"Write: {t_write:.3f}s ({orig_size/1048576/t_write:.1f} MB/s)")
        print(f"Video: {video_size/1048576:.2f} MB, Ratio: {ratio:.2f}x")
        print(f"Total: {total:.3f}s, Speed: {orig_size/1048576/total:.1f} MB/s")
    
    return {'ratio': ratio, 'encode_time': total, 
            'throughput': orig_size/1048576/total,
            'video_size': video_size, 'frames': nframes}


def decode_file(video_path, output_path, verbose=True):
    video_path, output_path = str(video_path), str(output_path)
    
    # Get video info
    cap = cv2.VideoCapture(video_path)
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    cap.release()
    
    if verbose:
        print(f"Video: {width}x{height}, {total_frames} frames")
    
    # Extract raw pixels via FFmpeg pipe
    t0 = time.time()
    tmp_raw = os.path.join(tempfile.mkdtemp(), 'decoded.rgb')
    
    cmd = ['ffmpeg', '-y', '-i', video_path,
           '-f', 'rawvideo', '-pix_fmt', 'rgb24', tmp_raw]
    subprocess.run(cmd, capture_output=True, timeout=600)
    
    t_extract = time.time() - t0
    
    # Read and convert directly (NO packbits!)
    t0 = time.time()
    raw_file = Path(tmp_raw)
    raw_size = raw_file.stat().st_size
    raw_bytes = raw_file.read_bytes()
    os.remove(tmp_raw)
    
    frame_size = width * height * 3
    nframes = raw_size // frame_size
    pixels = np.frombuffer(raw_bytes[:nframes * frame_size], dtype=np.uint8)
    
    # Parse header from first frame
    hdr_size = struct.calcsize('<4sBIHHBB')
    header = struct.unpack('<4sBIHHBB', pixels[:hdr_size].tobytes())
    magic = header[0]
    if magic != MAGIC:
        raise ValueError(f"Invalid header: {repr(magic)}")
    
    orig_size = header[2]
    
    # Extract data directly from pixel values (NO unpackbits!)
    data_bytes = pixels[hdr_size:hdr_size + orig_size]
    final = bytes(data_bytes)
    
    t_convert = time.time() - t0
    
    # Write output
    Path(output_path).parent.mkdir(parents=True, exist_ok=True)
    Path(output_path).write_bytes(final)
    
    total_time = t_extract + t_convert
    
    if verbose:
        raw_mb = raw_size / 1048576
        print(f"Extract: {t_extract:.3f}s ({raw_mb/t_extract:.0f} MB/s)")
        print(f"Convert: {t_convert:.3f}s ({orig_size/1048576/t_convert:.0f} MB/s)")
        print(f"Output: {len(final):,} bytes")
        print(f"Total: {total_time:.3f}s, Speed: {len(final)/1048576/total_time:.1f} MB/s")
    
    return {'decode_time': total_time, 
            'throughput': len(final)/1048576/total_time,
            'output_size': len(final)}


def benchmark():
    print('=' * 70)
    print('ULTRA FAST CODEC V3 - 8-bit direct encoding (no bits unpack)')
    print('=' * 70)
    
    sizes = [(10240, '10KB'), (102400, '100KB'), (1048576, '1MB'), 
             (10485760, '10MB'), (104857600, '100MB')]
    
    for sz, sn in sizes:
        data = os.urandom(sz)
        
        with tempfile.TemporaryDirectory() as tmpdir:
            inp = os.path.join(tmpdir, 'input.bin')
            vid = os.path.join(tmpdir, 'output.mp4')
            out = os.path.join(tmpdir, 'decoded.bin')
            
            Path(inp).write_bytes(data)
            
            er = encode_file(inp, vid, 1920, 1080, 30, 28, True, verbose=False)
            dr = decode_file(vid, out, verbose=False)
            
            decoded = Path(out).read_bytes()
            match = decoded == data
            
            print(f'{sn:6s} | enc={er["throughput"]:7.1f}MB/s dec={dr["throughput"]:7.1f}MB/s | ratio={er["ratio"]:5.2f}x | match={match}')


if __name__ == '__main__':
    benchmark()
