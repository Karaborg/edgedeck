"""NVIDIA GPU stats straight from the driver's NVML library (libnvidia-ml), through ctypes.

The same numbers nvidia-smi prints, without starting nvidia-smi every second (that cost a few percent of
a CPU core). Everything returns None when NVML isn't there or a call fails; the caller then falls back
to nvidia-smi."""
import ctypes
import threading

_lock = threading.Lock()
_lib = None      # the loaded library, False once loading failed
_dev = None      # handle of the first GPU (the one nvidia-smi lists first)
_last_seen = 0   # timestamp of the newest per-process sample we've read (microseconds)

NVML_SUCCESS, NVML_ERROR_NOT_FOUND, NVML_ERROR_INSUFFICIENT_SIZE = 0, 6, 7


class _Util(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _Mem(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


class _MemV2(ctypes.Structure):  # nvmlMemory_v2_t: "used" without the driver's reserved memory, as nvidia-smi shows
    _fields_ = [("version", ctypes.c_uint), ("total", ctypes.c_ulonglong), ("reserved", ctypes.c_ulonglong),
                ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


class _ProcUtil(ctypes.Structure):  # nvmlProcessUtilizationSample_t
    _fields_ = [("pid", ctypes.c_uint), ("timeStamp", ctypes.c_ulonglong), ("smUtil", ctypes.c_uint),
                ("memUtil", ctypes.c_uint), ("encUtil", ctypes.c_uint), ("decUtil", ctypes.c_uint)]


class _ProcInfo(ctypes.Structure):  # nvmlProcessInfo_t (v2 and v3 share this layout)
    _fields_ = [("pid", ctypes.c_uint), ("usedGpuMemory", ctypes.c_ulonglong),
                ("gpuInstanceId", ctypes.c_uint), ("computeInstanceId", ctypes.c_uint)]


def _init():
    """Load NVML once; False when there is no NVIDIA driver."""
    global _lib, _dev
    if _lib is not None:
        return bool(_lib)
    try:
        lib = ctypes.CDLL("libnvidia-ml.so.1")
        if lib.nvmlInit_v2() != NVML_SUCCESS:
            raise OSError("nvmlInit failed")
        dev = ctypes.c_void_p()
        if lib.nvmlDeviceGetHandleByIndex_v2(0, ctypes.byref(dev)) != NVML_SUCCESS:
            raise OSError("no GPU 0")
        _lib, _dev = lib, dev
    except (OSError, AttributeError):
        _lib = False
    return bool(_lib)


def gpu():
    """{"name", "util", "temp", "mem_used", "mem_total", "power", "clock"} like nvidia-smi's query, or None."""
    with _lock:
        if not _init():
            return None
        lib, dev = _lib, _dev
        name = ctypes.create_string_buffer(96)
        util, mem = _Util(), _Mem()
        temp, power, clock = ctypes.c_uint(), ctypes.c_uint(), ctypes.c_uint()
        if lib.nvmlDeviceGetName(dev, name, 96) or lib.nvmlDeviceGetUtilizationRates(dev, ctypes.byref(util)):
            return None
        v2 = _MemV2(version=ctypes.sizeof(_MemV2) | (2 << 24))
        if getattr(lib, "nvmlDeviceGetMemoryInfo_v2", None) and lib.nvmlDeviceGetMemoryInfo_v2(dev, ctypes.byref(v2)) == NVML_SUCCESS:
            mem.total, mem.used = v2.total, v2.used
        elif lib.nvmlDeviceGetMemoryInfo(dev, ctypes.byref(mem)):
            return None
        ok_t = lib.nvmlDeviceGetTemperature(dev, 0, ctypes.byref(temp)) == NVML_SUCCESS     # 0: the GPU die
        ok_p = lib.nvmlDeviceGetPowerUsage(dev, ctypes.byref(power)) == NVML_SUCCESS         # milliwatts
        ok_c = lib.nvmlDeviceGetClockInfo(dev, 0, ctypes.byref(clock)) == NVML_SUCCESS       # 0: graphics clock, MHz
    label = name.value.decode(errors="ignore").replace("NVIDIA GeForce ", "").replace("NVIDIA ", "")
    return {"name": label, "util": float(util.gpu), "temp": float(temp.value) if ok_t else None,
            "mem_used": float(mem.used), "mem_total": float(mem.total),
            "power": power.value / 1000 if ok_p else None, "clock": float(clock.value) if ok_c else None}


def _running(fn_names):
    """{pid: bytes of GPU memory} from the first of these NVML functions that exists."""
    out = {}
    for fn_name in fn_names:
        fn = getattr(_lib, fn_name, None)
        if fn is None:
            continue
        count = ctypes.c_uint(0)
        rc = fn(_dev, ctypes.byref(count), None)
        if rc == NVML_SUCCESS:
            return out
        if rc != NVML_ERROR_INSUFFICIENT_SIZE:
            return out
        count.value += 8  # processes may start between the two calls
        arr = (_ProcInfo * count.value)()
        if fn(_dev, ctypes.byref(count), arr) == NVML_SUCCESS:
            for p in arr[:count.value]:
                mem = p.usedGpuMemory if p.usedGpuMemory < (1 << 63) else 0  # "not available" is all ones
                out[p.pid] = max(out.get(p.pid, 0), mem)
        return out
    return out


def processes():
    """{pid: [sm %, memory MB]} for every process using the GPU, like nvidia-smi pmon, or None."""
    global _last_seen
    with _lock:
        if not _init():
            return None
        mem = _running(("nvmlDeviceGetGraphicsRunningProcesses_v3", "nvmlDeviceGetGraphicsRunningProcesses_v2"))
        for pid, b in _running(("nvmlDeviceGetComputeRunningProcesses_v3", "nvmlDeviceGetComputeRunningProcesses_v2")).items():
            mem[pid] = max(mem.get(pid, 0), b)
        sm = {}
        fn = getattr(_lib, "nvmlDeviceGetProcessUtilization", None)
        if fn is not None:
            count = ctypes.c_uint(0)
            rc = fn(_dev, None, ctypes.byref(count), ctypes.c_ulonglong(_last_seen))
            if rc == NVML_ERROR_INSUFFICIENT_SIZE and count.value:
                arr = (_ProcUtil * count.value)()
                if fn(_dev, arr, ctypes.byref(count), ctypes.c_ulonglong(_last_seen)) == NVML_SUCCESS:
                    seen = {}
                    for s in arr[:count.value]:  # several samples per process: average them
                        seen.setdefault(s.pid, []).append(s.smUtil)
                        _last_seen = max(_last_seen, s.timeStamp)
                    sm = {pid: sum(v) / len(v) for pid, v in seen.items()}
            elif rc not in (NVML_SUCCESS, NVML_ERROR_NOT_FOUND, NVML_ERROR_INSUFFICIENT_SIZE):
                return None
    return {pid: [float(sm.get(pid, 0.0)), mem.get(pid, 0) / 1048576] for pid in set(mem) | set(sm)}
