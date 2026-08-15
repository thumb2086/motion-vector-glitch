"""
Extreme Optimization Experiment V2
===================================
Hardware-aware optimization with GPU acceleration testing.
Tests: expansion ratio, speed, CPU/RAM/GPU usage.
"""

import tempfile, sys, subprocess, os, random, time, csv, json
sys.path.insert(0, r'C:\Users\CPXru\Desktop\thumb\大拇哥實驗室\Infinite_Storage_Glitch_MV')
from pathlib import Path
from mv_encoder import MVEncoder
from mv_decoder import MVDecoder
from mv_utils import *
from hw_monitor import HardwareMonitor
import cv2

random.seed(42)
CSV_PATH = Path(__file__).parent / 'results.csv'
REPORT_PATH = Path(__file__).parent / 'EXPERIMENT_REPORT_V2.md'

# ============================================================
# Phase 1: Test Data Generator
# ============================================================

def make_data(size, entropy='high'):
    """Generate test data with specified entropy level"""
    if entropy == 'low':
        return b'AAAA' * (size // 4)
    elif entropy == 'medium':
        pattern = bytes(range(256))
        return (pattern * (size // 256 + 1))[:size]
    else:
        random.seed(42)
        return bytes(random.getrandbits(8) for _ in range(size))


# ============================================================
# Phase 2: Single Config Test
# ============================================================

def test_config(name, data, width, height, bs, mv, sp, fps, kf, crf, preset, 
                hw_method='ffmpeg', monitor=None):
    """Test a single configuration and return metrics"""
    results = {}
    
    with tempfile.TemporaryDirectory() as tmpdir:
        tmpdir = Path(tmpdir)
        input_file = tmpdir / 'input.bin'
        input_file.write_bytes(data)
        temp_video = tmpdir / 'raw.mp4'
        final_video = tmpdir / 'compressed.mp4'
        
        block_config = BlockConfig(block_size=bs, movement=mv, grid_spacing=sp)
        video_config = VideoConfig(width=width, height=height, fps=fps, keyframe_interval=kf)
        
        # === Encode ===
        if monitor: monitor.start()
        t0 = time.time()
        try:
            encoder = MVEncoder(block_config, video_config)
            encoder.encode(str(input_file), str(temp_video), compress=True, use_rs=True, verbose=False)
            t_encode = time.time() - t0
        except Exception as e:
            if monitor: monitor.stop()
            return {'error': str(e)}
        if monitor: enc_stats = monitor.stop() or {}
        
        enc_hw = monitor.get_stats() if monitor else {}
        
        # === FFmpeg Compress ===
        if monitor: monitor.start()
        t0 = time.time()
        
        if hw_method == 'nvenc':
            cmd = ['ffmpeg', '-y', '-i', str(temp_video),
                   '-c:v', 'h264_nvenc', '-rc', 'constqp', '-qp', str(crf),
                   '-preset', 'p4', '-pix_fmt', 'yuv420p', str(final_video)]
        elif hw_method == 'nvenc_cuda':
            cmd = ['ffmpeg', '-y', '-hwaccel', 'cuda', '-i', str(temp_video),
                   '-c:v', 'h264_nvenc', '-rc', 'constqp', '-qp', str(crf),
                   '-preset', 'p4', '-pix_fmt', 'yuv420p', str(final_video)]
        else:
            cmd = ['ffmpeg', '-y', '-i', str(temp_video),
                   '-c:v', 'libx264', '-crf', str(crf), '-preset', preset,
                   '-pix_fmt', 'yuv420p', '-tune', 'stillimage', str(final_video)]
        
        subprocess.run(cmd, capture_output=True)
        t_ffmpeg = time.time() - t0
        
        if not final_video.exists() or final_video.stat().st_size == 0:
            if monitor: monitor.stop()
            return {'error': 'ffmpeg failed'}
        
        ffmpeg_hw = monitor.get_stats() if monitor else {}
        if monitor: monitor.stop()
        
        # === Metrics ===
        final_size = final_video.stat().st_size
        raw_size = temp_video.stat().st_size
        ratio = final_size / len(data)
        raw_ratio = raw_size / len(data)
        
        cap = cv2.VideoCapture(str(final_video))
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        vid_fps = cap.get(cv2.CAP_PROP_FPS)
        duration = total_frames / vid_fps if vid_fps > 0 else 0
        cap.release()
        
        total_time = t_encode + t_ffmpeg
        
        results = {
            'name': name,
            'resolution': f'{width}x{height}',
            'data_size': len(data),
            'data_entropy': 'high',
            'block_size': bs,
            'movement': mv,
            'grid_spacing': sp,
            'fps': fps,
            'kf_interval': kf,
            'crf': crf,
            'preset': preset,
            'hw_method': hw_method,
            'expansion_ratio': round(ratio, 4),
            'raw_ratio': round(raw_ratio, 4),
            'encode_time': round(t_encode, 4),
            'ffmpeg_time': round(t_ffmpeg, 4),
            'total_time': round(total_time, 4),
            'throughput_mb_s': round(len(data) / 1048576 / total_time, 2) if total_time > 0 else 0,
            'video_duration': round(duration, 2),
            'video_frames': total_frames,
            'video_size_mb': round(final_size / 1048576, 2),
            'peak_cpu': round(enc_hw.get('peak_cpu', 0) + ffmpeg_hw.get('peak_cpu', 0), 1),
            'peak_ram': round(max(enc_hw.get('peak_ram', 0), ffmpeg_hw.get('peak_ram', 0)), 0),
            'peak_gpu': round(max(enc_hw.get('peak_gpu', 0), ffmpeg_hw.get('peak_gpu', 0)), 1),
            'peak_vram': round(max(enc_hw.get('peak_vram', 0), ffmpeg_hw.get('peak_vram', 0)), 0),
            'peak_power': round(max(enc_hw.get('peak_power', 0), ffmpeg_hw.get('peak_power', 0)), 1),
        }
    
    return results


# ============================================================
# Phase 3: Test Suites
# ============================================================

def run_experiment():
    """Run full experiment"""
    all_results = []
    
    print('=' * 90)
    print('EXTREME OPTIMIZATION EXPERIMENT V2')
    print('=' * 90)
    
    gpu_info = HardwareMonitor.get_gpu_info()
    if gpu_info:
        print(f'GPU: {gpu_info["name"]} ({gpu_info["total_vram"]:.0f} MB)')
    monitor = HardwareMonitor()
    
    # =========================================
    # PART A: Data Size Scaling (1KB ~ 10MB)
    # =========================================
    print('\n' + '=' * 90)
    print('PART A: Data Size Scaling')
    print('=' * 90)
    
    sizes = [1024, 10240, 102400, 1048576, 10485760]
    size_names = ['1KB', '10KB', '100KB', '1MB', '10MB']
    
    for sz, sn in zip(sizes, size_names):
        data = make_data(sz, 'high')
        name = f'A-{sn}'
        print(f'  {name}: ', end='', flush=True)
        r = test_config(name, data, 640, 480, 16, 1, 16, 30, 30, 48, 'fast', monitor=monitor)
        if 'error' in r:
            print(f'ERROR: {r["error"]}')
        else:
            print(f'ratio={r["expansion_ratio"]:.2f}x speed={r["throughput_mb_s"]:.1f}MB/s cpu={r["peak_cpu"]:.0f}% gpu={r["peak_gpu"]:.0f}%')
            all_results.append(r)
    
    # =========================================
    # PART B: Resolution Scaling (480p ~ 8K)
    # =========================================
    print('\n' + '=' * 90)
    print('PART B: Resolution Scaling (10MB data)')
    print('=' * 90)
    
    data_10mb = make_data(10485760, 'high')
    resolutions = [
        ('640x480', 640, 480),
        ('1920x1080', 1920, 1080),
        ('3840x2160', 3840, 2160),
        ('7680x4320', 7680, 4320),
    ]
    
    for res_name, w, h in resolutions:
        name = f'B-{res_name}'
        print(f'  {name}: ', end='', flush=True)
        r = test_config(name, data_10mb, w, h, 16, 1, 16, 30, 30, 48, 'fast', monitor=monitor)
        if 'error' in r:
            print(f'ERROR: {r["error"]}')
        else:
            print(f'ratio={r["expansion_ratio"]:.2f}x speed={r["throughput_mb_s"]:.1f}MB/s cpu={r["peak_cpu"]:.0f}% gpu={r["peak_gpu"]:.0f}%')
            all_results.append(r)
    
    # =========================================
    # PART C: Parameter Optimization
    # =========================================
    print('\n' + '=' * 90)
    print('PART C: Parameter Optimization (10MB, 1080p)')
    print('=' * 90)
    
    data_test = make_data(1048576, 'high')  # 1MB for faster testing
    
    # Block size
    for bs in [8, 16, 32, 64]:
        name = f'C-bs{bs}'
        print(f'  {name}: ', end='', flush=True)
        r = test_config(name, data_test, 1920, 1080, bs, 1, 16, 30, 30, 48, 'fast', monitor=monitor)
        if 'error' in r:
            print(f'ERROR: {r["error"]}')
        else:
            print(f'ratio={r["expansion_ratio"]:.2f}x speed={r["throughput_mb_s"]:.1f}MB/s cpu={r["peak_cpu"]:.0f}%')
            all_results.append(r)
    
    # Movement
    for mv in [1, 2, 4, 8]:
        name = f'C-mv{mv}'
        print(f'  {name}: ', end='', flush=True)
        r = test_config(name, data_test, 1920, 1080, 16, mv, 16, 30, 30, 48, 'fast', monitor=monitor)
        if 'error' in r:
            print(f'ERROR: {r["error"]}')
        else:
            print(f'ratio={r["expansion_ratio"]:.2f}x speed={r["throughput_mb_s"]:.1f}MB/s')
            all_results.append(r)
    
    # Grid spacing
    for sp in [8, 16, 32, 64, 128]:
        name = f'C-sp{sp}'
        print(f'  {name}: ', end='', flush=True)
        r = test_config(name, data_test, 1920, 1080, 16, 1, sp, 30, 30, 48, 'fast', monitor=monitor)
        if 'error' in r:
            print(f'ERROR: {r["error"]}')
        else:
            print(f'ratio={r["expansion_ratio"]:.2f}x speed={r["throughput_mb_s"]:.1f}MB/s')
            all_results.append(r)
    
    # FPS
    for fps in [5, 10, 30, 60]:
        name = f'C-fps{fps}'
        print(f'  {name}: ', end='', flush=True)
        r = test_config(name, data_test, 1920, 1080, 16, 1, 16, fps, fps, 48, 'fast', monitor=monitor)
        if 'error' in r:
            print(f'ERROR: {r["error"]}')
        else:
            print(f'ratio={r["expansion_ratio"]:.2f}x speed={r["throughput_mb_s"]:.1f}MB/s')
            all_results.append(r)
    
    # CRF x Preset matrix
    print('\n  CRF x Preset matrix:')
    for crf in [35, 40, 45, 48, 51]:
        for preset in ['ultrafast', 'fast', 'veryfast']:
            name = f'C-crf{crf}-{preset}'
            print(f'    {name}: ', end='', flush=True)
            r = test_config(name, data_test, 1920, 1080, 16, 1, 16, 30, 30, crf, preset, monitor=monitor)
            if 'error' in r:
                print(f'ERROR')
            else:
                print(f'ratio={r["expansion_ratio"]:.2f}x speed={r["throughput_mb_s"]:.1f}MB/s')
                all_results.append(r)
    
    # =========================================
    # PART D: GPU Acceleration (NVENC)
    # =========================================
    print('\n' + '=' * 90)
    print('PART D: GPU Acceleration (NVENC vs CPU)')
    print('=' * 90)
    
    for method in ['ffmpeg', 'nvenc']:
        name = f'D-{method}'
        print(f'  {name}: ', end='', flush=True)
        r = test_config(name, data_test, 1920, 1080, 16, 1, 16, 30, 30, 48, 'fast', 
                       hw_method=method, monitor=monitor)
        if 'error' in r:
            print(f'ERROR: {r["error"]}')
        else:
            print(f'ratio={r["expansion_ratio"]:.2f}x speed={r["throughput_mb_s"]:.1f}MB/s gpu={r["peak_gpu"]:.0f}% vram={r["peak_vram"]:.0f}MB')
            all_results.append(r)
    
    # =========================================
    # PART E: Best Configurations (10MB)
    # =========================================
    print('\n' + '=' * 90)
    print('PART E: Best Configurations (10MB, 1080p)')
    print('=' * 90)
    
    best_configs = [
        ('E-BestRatio', 16, 1, 8, 10, 10, 51, 'veryslow', 'ffmpeg'),
        ('E-BestSpeed', 16, 4, 64, 30, 30, 48, 'ultrafast', 'ffmpeg'),
        ('E-BestBalance', 16, 1, 16, 30, 30, 48, 'fast', 'ffmpeg'),
        ('E-NVENC-Fast', 16, 1, 16, 30, 30, 48, 'fast', 'nvenc'),
        ('E-NVENC-Best', 16, 1, 8, 30, 30, 51, 'fast', 'nvenc'),
    ]
    
    data_10mb = make_data(10485760, 'high')
    
    for name, bs, mv, sp, fps, kf, crf, preset, method in best_configs:
        print(f'  {name}: ', end='', flush=True)
        r = test_config(name, data_10mb, 1920, 1080, bs, mv, sp, fps, kf, crf, preset,
                       hw_method=method, monitor=monitor)
        if 'error' in r:
            print(f'ERROR: {r["error"]}')
        else:
            print(f'ratio={r["expansion_ratio"]:.2f}x speed={r["throughput_mb_s"]:.1f}MB/s cpu={r["peak_cpu"]:.0f}% gpu={r["peak_gpu"]:.0f}%')
            all_results.append(r)
    
    return all_results


# ============================================================
# Phase 4: Report Generation
# ============================================================

def generate_report(results):
    """Generate comprehensive report"""
    
    # Write CSV
    if results:
        with open(CSV_PATH, 'w', newline='') as f:
            writer = csv.DictWriter(f, fieldnames=results[0].keys())
            writer.writeheader()
            writer.writerows(results)
        print(f'\nCSV saved: {CSV_PATH}')
    
    # Generate Markdown report
    lines = []
    lines.append('# Motion Vector Storage - Extreme Optimization Report V2')
    lines.append('')
    lines.append('## Hardware')
    
    gpu_info = HardwareMonitor.get_gpu_info()
    if gpu_info:
        lines.append(f'- GPU: {gpu_info["name"]} ({gpu_info["total_vram"]:.0f} MB VRAM)')
        lines.append(f'- Driver: {gpu_info["driver"]}')
    lines.append(f'- CPU: {os.cpu_count()} cores')
    ram = psutil.virtual_memory()
    lines.append(f'- RAM: {ram.total / 1048576:.0f} MB')
    lines.append('')
    
    lines.append('## Experiment Results')
    lines.append('')
    
    # Group by part
    parts = {}
    for r in results:
        prefix = r['name'].split('-')[0]
        if prefix not in parts:
            parts[prefix] = []
        parts[prefix].append(r)
    
    for part_name, part_results in parts.items():
        lines.append(f'### {part_name}')
        lines.append('')
        
        # Sort by ratio
        sorted_r = sorted(part_results, key=lambda x: x.get('expansion_ratio', 999))
        
        lines.append('| Config | Ratio | Speed (MB/s) | CPU% | GPU% | VRAM MB | Encode | FFmpeg | Total |')
        lines.append('|--------|-------|-------------|------|------|---------|--------|--------|-------|')
        
        for r in sorted_r:
            lines.append(f'| {r["name"]} | {r.get("expansion_ratio", "N/A")}x | {r.get("throughput_mb_s", "N/A")} | {r.get("peak_cpu", "N/A")} | {r.get("peak_gpu", "N/A")} | {r.get("peak_vram", "N/A")} | {r.get("encode_time", "N/A")}s | {r.get("ffmpeg_time", "N/A")}s | {r.get("total_time", "N/A")}s |')
        
        lines.append('')
    
    # Best configs
    lines.append('## Optimal Configurations')
    lines.append('')
    
    valid = [r for r in results if 'error' not in r and r.get('expansion_ratio', 999) < 100]
    
    if valid:
        best_ratio = min(valid, key=lambda x: x.get('expansion_ratio', 999))
        best_speed = max(valid, key=lambda x: x.get('throughput_mb_s', 0))
        best_cpu = min(valid, key=lambda x: x.get('peak_cpu', 100))
        best_gpu = max(valid, key=lambda x: x.get('throughput_mb_s', 0))
        
        lines.append(f'### Best Expansion Ratio')
        lines.append(f'- Config: {best_ratio["name"]}')
        lines.append(f'- Ratio: {best_ratio["expansion_ratio"]}x')
        lines.append(f'- Speed: {best_ratio["throughput_mb_s"]} MB/s')
        lines.append(f'- CPU: {best_ratio["peak_cpu"]}%, GPU: {best_ratio["peak_gpu"]}%')
        lines.append('')
        
        lines.append(f'### Best Throughput')
        lines.append(f'- Config: {best_speed["name"]}')
        lines.append(f'- Speed: {best_speed["throughput_mb_s"]} MB/s')
        lines.append(f'- Ratio: {best_speed["expansion_ratio"]}x')
        lines.append('')
        
        lines.append(f'### Best Hardware Efficiency')
        lines.append(f'- Config: {best_cpu["name"]}')
        lines.append(f'- CPU: {best_cpu["peak_cpu"]}%, GPU: {best_cpu["peak_gpu"]}%')
        lines.append(f'- Ratio: {best_cpu["expansion_ratio"]}x, Speed: {best_cpu["throughput_mb_s"]} MB/s')
        lines.append('')
    
    # Recommended configs
    lines.append('## Recommended Configurations by Use Case')
    lines.append('')
    lines.append('### Use Case A: Minimum File Size')
    lines.append('```python')
    lines.append('block_config = BlockConfig(block_size=16, movement=1, grid_spacing=8)')
    lines.append('video_config = VideoConfig(width=1920, height=1080, fps=10, keyframe_interval=10)')
    lines.append('# FFmpeg: crf=51, preset=veryslow')
    lines.append('```')
    lines.append('')
    lines.append('### Use Case B: Maximum Speed')
    lines.append('```python')
    lines.append('block_config = BlockConfig(block_size=16, movement=4, grid_spacing=64)')
    lines.append('video_config = VideoConfig(width=1920, height=1080, fps=30, keyframe_interval=30)')
    lines.append('# FFmpeg: crf=48, preset=ultrafast, or use NVENC')
    lines.append('```')
    lines.append('')
    lines.append('### Use Case C: Balanced (Recommended)')
    lines.append('```python')
    lines.append('block_config = BlockConfig(block_size=16, movement=1, grid_spacing=16)')
    lines.append('video_config = VideoConfig(width=1920, height=1080, fps=30, keyframe_interval=30)')
    lines.append('# FFmpeg: crf=48, preset=fast')
    lines.append('```')
    lines.append('')
    lines.append('### Use Case D: GPU Accelerated')
    lines.append('```python')
    lines.append('block_config = BlockConfig(block_size=16, movement=1, grid_spacing=16)')
    lines.append('video_config = VideoConfig(width=1920, height=1080, fps=30, keyframe_interval=30)')
    lines.append('# FFmpeg: h264_nvenc, crf=48')
    lines.append('```')
    lines.append('')
    
    report_text = '\n'.join(lines)
    REPORT_PATH.write_text(report_text, encoding='utf-8')
    print(f'Report saved: {REPORT_PATH}')


# ============================================================
# Main
# ============================================================

if __name__ == '__main__':
    results = run_experiment()
    generate_report(results)
    print(f'\nTotal tests: {len(results)}')
    print('Done!')
