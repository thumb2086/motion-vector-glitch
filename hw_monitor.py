"""
Hardware Monitor - CPU/RAM/GPU monitoring
"""

import time
import threading
import psutil

try:
    import pynvml
    pynvml.nvmlInit()
    NVML_AVAILABLE = True
except:
    NVML_AVAILABLE = False


class HardwareMonitor:
    """Background hardware monitor"""
    
    def __init__(self, gpu_device=0):
        self.gpu_device = gpu_device
        self.running = False
        self.thread = None
        self.data = {
            'cpu': [],
            'ram': [],
            'gpu_util': [],
            'gpu_mem': [],
            'power': [],
            'timestamps': [],
        }
        self.start_time = None
        self.peak_cpu = 0
        self.peak_ram = 0
        self.peak_gpu = 0
        self.peak_vram = 0
        self.peak_power = 0
        
    def _sample(self):
        """Sample hardware stats"""
        elapsed = time.time() - self.start_time
        
        cpu = psutil.cpu_percent(interval=None)
        ram = psutil.virtual_memory().used / 1048576  # MB
        
        self.data['cpu'].append(cpu)
        self.data['ram'].append(ram)
        self.data['timestamps'].append(elapsed)
        
        self.peak_cpu = max(self.peak_cpu, cpu)
        self.peak_ram = max(self.peak_ram, ram)
        
        if NVML_AVAILABLE:
            try:
                util = pynvml.nvmlDeviceGetUtilizationRates(self.gpu_device)
                mem = pynvml.nvmlDeviceGetMemoryInfo(self.gpu_device)
                power = pynvml.nvmlDeviceGetPowerUsage(self.gpu_device) / 1000  # mW -> W
                
                self.data['gpu_util'].append(util.gpu)
                self.data['gpu_mem'].append(mem.used / 1048576)  # MB
                self.data['power'].append(power)
                
                self.peak_gpu = max(self.peak_gpu, util.gpu)
                self.peak_vram = max(self.peak_vram, mem.used / 1048576)
                self.peak_power = max(self.peak_power, power)
            except:
                self.data['gpu_util'].append(0)
                self.data['gpu_mem'].append(0)
                self.data['power'].append(0)
        else:
            self.data['gpu_util'].append(0)
            self.data['gpu_mem'].append(0)
            self.data['power'].append(0)
    
    def _monitor_loop(self):
        """Background monitoring loop"""
        while self.running:
            self._sample()
            time.sleep(0.1)
    
    def start(self):
        """Start monitoring"""
        self.running = True
        self.start_time = time.time()
        self.data = {k: [] for k in self.data}
        self.peak_cpu = 0
        self.peak_ram = 0
        self.peak_gpu = 0
        self.peak_vram = 0
        self.peak_power = 0
        self.thread = threading.Thread(target=self._monitor_loop, daemon=True)
        self.thread.start()
        psutil.cpu_percent()  # Initialize
    
    def stop(self):
        """Stop monitoring"""
        self.running = False
        if self.thread:
            self.thread.join(timeout=2)
    
    def get_stats(self):
        """Get summary statistics"""
        if not self.data['cpu']:
            return {}
        
        return {
            'avg_cpu': sum(self.data['cpu']) / len(self.data['cpu']),
            'peak_cpu': self.peak_cpu,
            'avg_ram': sum(self.data['ram']) / len(self.data['ram']),
            'peak_ram': self.peak_ram,
            'avg_gpu': sum(self.data['gpu_util']) / max(1, len(self.data['gpu_util'])),
            'peak_gpu': self.peak_gpu,
            'avg_vram': sum(self.data['gpu_mem']) / max(1, len(self.data['gpu_mem'])),
            'peak_vram': self.peak_vram,
            'avg_power': sum(self.data['power']) / max(1, len(self.data['power'])),
            'peak_power': self.peak_power,
            'samples': len(self.data['cpu']),
        }
    
    def get_gpu_info():
        """Get static GPU info"""
        if not NVML_AVAILABLE:
            return None
        try:
            handle = pynvml.nvmlDeviceGetHandleByIndex(0)
            name = pynvml.nvmlDeviceGetName(handle)
            if isinstance(name, bytes):
                name = name.decode()
            mem = pynvml.nvmlDeviceGetMemoryInfo(handle)
            return {
                'name': name,
                'total_vram': mem.total / 1048576,
                'driver': pynvml.nvmlSystemGetDriverVersion(),
            }
        except:
            return None


if __name__ == '__main__':
    print('Hardware Monitor Test')
    print('=' * 40)
    
    gpu_info = HardwareMonitor.get_gpu_info()
    if gpu_info:
        print(f'GPU: {gpu_info["name"]}')
        print(f'VRAM: {gpu_info["total_vram"]:.0f} MB')
        print(f'Driver: {gpu_info["driver"]}')
    else:
        print('GPU: Not available')
    
    monitor = HardwareMonitor()
    monitor.start()
    print('\nMonitoring for 3 seconds...')
    time.sleep(3)
    monitor.stop()
    
    stats = monitor.get_stats()
    print(f'\nAvg CPU: {stats["avg_cpu"]:.1f}%')
    print(f'Peak CPU: {stats["peak_cpu"]:.1f}%')
    print(f'Avg RAM: {stats["avg_ram"]:.1f} MB')
    print(f'Peak RAM: {stats["peak_ram"]:.1f} MB')
    print(f'Avg GPU: {stats["avg_gpu"]:.1f}%')
    print(f'Peak GPU: {stats["peak_gpu"]:.1f}%')
