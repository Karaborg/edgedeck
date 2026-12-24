"""System statistics: CPU, GPU (NVIDIA / AMD), memory, network, sensors, disks, top processes.

Only reads /proc and /sys (plus nvidia-smi when it exists). Must run on the host, not in a sandbox.
"""
import glob
import os
import shutil
import subprocess
import threading
import time

import nvml

import devices as devmod


def read(path, default=None):
    try:
        with open(path) as f:
            return f.read().strip()
    except Exception:
        return default


def hwmon_by_name():
    out = {}
    for h in glob.glob("/sys/class/hwmon/hwmon*"):
        name = read(os.path.join(h, "name"))
        if name:
            out.setdefault(name, []).append(h)
    return out


def hwmon_value(path, prefix, label=None, index=None):
    """Value of the sensor whose label matches, or of the given index."""
    if index is not None:
        v = read(f"{path}/{prefix}{index}_input")
        return int(v) if v and v.lstrip("-").isdigit() else None
    try:
        for fn in os.listdir(path):
            if fn.startswith(prefix) and fn.endswith("_label") and read(os.path.join(path, fn)) == label:
                v = read(os.path.join(path, fn.replace("_label", "_input")))
                return int(v) if v and v.lstrip("-").isdigit() else None
    except Exception:
        pass
    return None


# Process names that should be grouped under one friendly name
PROC_GROUPS = {
    "firefox": "Firefox", "firefox-bin": "Firefox", "Web Content": "Firefox", "Isolated Web Co": "Firefox",
    "Privileged Cont": "Firefox", "WebExtensions": "Firefox", "RDD Process": "Firefox", "forkserver": "Firefox",
    "steamwebhelper": "Steam", "steam": "Steam",
    "chrome": "Chrome", "claude-desktop": "Claude", "chromium": "Chromium", "kwin_wayland": "KWin", "WebKitWebProces": "WebKit", "WebKitWebProcess": "WebKit", "plasmashell": "Plasma",
}
WRAPPERS = ("python3", "python", "bash", "sh", "wine64-preloader", "wine-preloader", "wineserver", "bwrap")


class Sampler:
    def __init__(self, get_config, all_disks=None):
        self.get_config = get_config
        self.all_disks = all_disks  # used when the config doesn't pick disks
        self.lock = threading.Lock()
        self.data = {}
        self.prev_cpu = self.prev_net = self.prev_energy = None
        self.gpu, self.gpu_t = {}, 0
        self.has_nvidia = shutil.which("nvidia-smi") is not None or nvml.gpu() is not None
        self.other_gpu = None if self.has_nvidia else self.find_gpu()
        self.prev_gpu_energy = None
        self.prev_ticks, self.proc_names = {}, {}
        self.procs_t, self.procs_last = 0, {}
        self.dev_t, self.dev_last = 0, []
        self.hw, self.hw_files, self.hw_t = {}, {}, 0
        self.slow, self.slow_t = {"dimm": [], "nvme": []}, 0
        self.full_until = 0  # someone looks at the system monitor until then; otherwise only the cheap numbers

    # ---- CPU ----
    def cpu(self):
        cur = []
        with open("/proc/stat") as f:
            for line in f:
                if line.startswith("cpu"):
                    vals = list(map(int, line.split()[1:9]))
                    cur.append((sum(vals), vals[3] + vals[4]))
        usage = []
        if self.prev_cpu and len(self.prev_cpu) == len(cur):
            for (t, i), (pt, pi) in zip(cur, self.prev_cpu):
                dt = t - pt
                usage.append(round(100 * (1 - (i - pi) / dt), 1) if dt > 0 else 0.0)
        self.prev_cpu = cur
        return (usage[0], usage[1:]) if usage else (0.0, [])

    @staticmethod
    def cpu_freq():
        mhz = []
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("cpu MHz"):
                    mhz.append(float(line.split(":")[1]))
        if not mhz:  # e.g. ARM: use cpufreq instead
            for p in glob.glob("/sys/devices/system/cpu/cpu*/cpufreq/scaling_cur_freq"):
                v = read(p)
                if v and v.isdigit():
                    mhz.append(int(v) / 1000)
        return (round(max(mhz)), round(sum(mhz) / len(mhz))) if mhz else (None, None)

    @staticmethod
    def cpu_name():
        with open("/proc/cpuinfo") as f:
            for line in f:
                if line.startswith("model name"):
                    return line.split(":", 1)[1].strip()
        return "CPU"

    # ---- memory ----
    @staticmethod
    def mem():
        info = {}
        with open("/proc/meminfo") as f:
            for line in f:
                k, v = line.split(":")
                info[k] = int(v.split()[0]) * 1024
        total = info["MemTotal"]
        cached = info.get("Cached", 0) + info.get("Buffers", 0) + info.get("SReclaimable", 0) - info.get("Shmem", 0)
        return {"used": total - info["MemAvailable"], "total": total, "cached": max(0, cached),
                "swap_used": info["SwapTotal"] - info["SwapFree"], "swap_total": info["SwapTotal"]}

    # ---- network ----
    def net(self, dt):
        rx = tx = 0
        with open("/proc/net/dev") as f:
            for line in f.readlines()[2:]:
                name, rest = line.split(":", 1)
                name = name.strip()
                if name == "lo" or name.startswith(("veth", "docker", "br-", "virbr", "podman", "tun", "tailscale", "wg")):
                    continue
                p = rest.split()
                rx += int(p[0]); tx += int(p[8])
        rate = (0, 0)
        if self.prev_net and dt > 0:
            rate = (max(0, (rx - self.prev_net[0]) / dt), max(0, (tx - self.prev_net[1]) / dt))
        self.prev_net = (rx, tx)
        return {"rx": rate[0], "tx": rate[1]}

    # ---- GPU ----
    @staticmethod
    def pci_name(vendor, device):
        """Marketing name from the PCI ID database, e.g. 'Radeon RX 7900 XTX' or 'UHD Graphics 770'."""
        v, d = vendor.replace("0x", "").lower(), device.replace("0x", "").lower()
        for path in ("/usr/share/hwdata/pci.ids", "/usr/share/misc/pci.ids", "/usr/share/pci.ids"):
            try:
                with open(path, encoding="utf-8", errors="replace") as f:
                    in_vendor = False
                    for line in f:
                        if line.startswith("#") or not line.strip():
                            continue  # comments can sit inside a vendor's list
                        if not line.startswith("\t"):
                            in_vendor = line.startswith(v + " ")
                        elif in_vendor and line.startswith("\t" + d + " "):
                            name = line.strip()[len(d):].strip()
                            if "[" in name and "]" in name:
                                name = name[name.index("[") + 1:name.rindex("]")]
                            return name
            except OSError:
                continue
        return None

    def find_gpu(self):
        """The GPU to show when there's no NVIDIA card: the AMD card with the most VRAM, else Intel."""
        best = None
        for dev in sorted(glob.glob("/sys/class/drm/card[0-9]*/device")):
            vendor = read(f"{dev}/vendor")
            if vendor == "0x1002" and os.path.exists(f"{dev}/gpu_busy_percent"):
                rank = 2e15 + int(read(f"{dev}/mem_info_vram_total", "0") or 0)
            elif vendor == "0x8086" and read(f"{dev}/class", "").startswith("0x03"):
                rank = 1
            else:
                continue
            if not best or rank > best[0]:
                best = (rank, dev, vendor)
        if not best:
            return None
        _, dev, vendor = best
        name = read(f"{dev}/product_name") or self.pci_name(vendor, read(f"{dev}/device", ""))
        brand = "AMD" if vendor == "0x1002" else "Intel"
        if not name:
            name = "AMD Radeon" if brand == "AMD" else "Intel Graphics"
        return {"dev": dev, "vendor": brand, "name": name}

    def gpu_stats(self):
        if time.time() - self.gpu_t < 1.5:
            return self.gpu
        dt = time.time() - self.gpu_t
        self.gpu_t = time.time()
        try:
            if self.has_nvidia:
                self.gpu = self.nvidia()
            elif self.other_gpu:
                self.gpu = self.amd() if self.other_gpu["vendor"] == "AMD" else self.intel(dt)
        except Exception:
            pass
        return self.gpu

    @staticmethod
    def nvidia():
        g = nvml.gpu()  # straight from the driver; nvidia-smi only when that isn't possible
        if g:
            return g
        q = "name,utilization.gpu,temperature.gpu,memory.used,memory.total,power.draw,clocks.gr"
        out = subprocess.run(["nvidia-smi", f"--query-gpu={q}", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=3).stdout.strip().splitlines()[0]
        p = [x.strip() for x in out.split(",")]

        def num(x):
            try:
                return float(x)
            except ValueError:
                return None
        return {"name": p[0].replace("NVIDIA GeForce ", "").replace("NVIDIA ", ""), "util": num(p[1]), "temp": num(p[2]),
                "mem_used": (num(p[3]) or 0) * 1048576, "mem_total": (num(p[4]) or 0) * 1048576,
                "power": num(p[5]), "clock": num(p[6])}

    def hwmon_of(self, dev):
        return (glob.glob(f"{dev}/hwmon/hwmon*") or [None])[0]

    def amd(self):
        d = self.other_gpu["dev"]
        hw = self.hwmon_of(d)
        g = {"name": self.other_gpu["name"], "util": float(read(f"{d}/gpu_busy_percent", "0") or 0),
             "mem_used": int(read(f"{d}/mem_info_vram_used", "0") or 0),
             "mem_total": int(read(f"{d}/mem_info_vram_total", "0") or 0), "temp": None, "power": None, "clock": None}
        if hw:
            t = hwmon_value(hw, "temp", "edge") or hwmon_value(hw, "temp", index=1)
            g["temp"] = t / 1000 if t else None
            pw = read(f"{hw}/power1_average") or read(f"{hw}/power1_input")
            g["power"] = int(pw) / 1e6 if pw and pw.isdigit() else None
            f = read(f"{hw}/freq1_input")
            g["clock"] = int(f) / 1e6 if f and f.isdigit() else None
        return g

    def intel(self, dt):
        """Intel graphics: clock, temperature and power where the driver shares them. Busy % needs
        root (perf), so it isn't shown. Integrated GPUs use system memory, so there's no VRAM."""
        d = self.other_gpu["dev"]
        card = os.path.dirname(d)
        clock = read(f"{card}/gt_act_freq_mhz") or (glob.glob(f"{d}/tile0/gt0/freq0/act_freq") and read(glob.glob(f"{d}/tile0/gt0/freq0/act_freq")[0]))
        g = {"name": self.other_gpu["name"], "util": None, "mem_used": 0, "mem_total": 0, "temp": None, "power": None,
             "clock": float(clock) if clock and str(clock).isdigit() else None, "shared_memory": True}
        hw = self.hwmon_of(d)
        if hw:
            t = hwmon_value(hw, "temp", index=1) or hwmon_value(hw, "temp", index=2)
            g["temp"] = t / 1000 if t else None
            e = read(f"{hw}/energy1_input")
            if e and e.isdigit():
                e = int(e)
                if self.prev_gpu_energy is not None and dt > 0 and e >= self.prev_gpu_energy:
                    g["power"] = round((e - self.prev_gpu_energy) / 1e6 / dt, 1)
                self.prev_gpu_energy = e
        return g

    # ---- sensors ----
    def _hw(self):
        """Sensor chips by name, and which file holds each value: looked up once a minute, not every second."""
        if time.time() - self.hw_t > 60:
            self.hw, self.hw_files, self.hw_t = hwmon_by_name(), {}, time.time()
        return self.hw

    def _val(self, path, prefix, label=None, index=None):
        key = (path, prefix, label, index)
        f = self.hw_files.get(key)
        if f is None:
            f = f"{path}/{prefix}{index}_input" if index is not None else ""
            if label is not None:
                try:
                    f = next((os.path.join(path, n.replace("_label", "_input")) for n in os.listdir(path)
                              if n.startswith(prefix) and n.endswith("_label") and read(os.path.join(path, n)) == label), "")
                except OSError:
                    f = ""
            self.hw_files[key] = f
        v = read(f) if f else None
        return int(v) if v and v.lstrip("-").isdigit() else None

    def sensors(self, dt):
        hw = self._hw()
        hwmon_value = lambda p, prefix, label=None, index=None: self._val(p, prefix, label, index)
        s = {}
        for name, label in (("k10temp", "Tctl"), ("coretemp", "Package id 0"), ("zenpower", "Tdie")):
            if name in hw:
                t = hwmon_value(hw[name][0], "temp", label)
                s["cpu_temp"] = t / 1000 if t else None
                break
        # All-in-one liquid coolers with a kernel driver (NZXT Kraken etc.)
        for name in ("kraken2023", "kraken2023elite", "kraken3", "kraken2", "x53", "z53"):
            if name in hw:
                p = hw[name][0]
                ct = hwmon_value(p, "temp", "Coolant temp") or hwmon_value(p, "temp", index=1)
                s["coolant"] = ct / 1000 if ct else None
                s["pump"] = hwmon_value(p, "fan", "Pump speed")
                s["fan"] = hwmon_value(p, "fan", "Fan speed")
                break
        # CPU package power (AMD: zenergy / amd_energy, Intel: RAPL)
        e = None
        for name in ("zenergy", "amd_energy"):
            if name in hw:
                e = hwmon_value(hw[name][0], "energy", "Esocket0")
                break
        if e is None:
            v = read("/sys/class/powercap/intel-rapl:0/energy_uj")  # often root-only; then no power shown
            e = int(v) if v and v.isdigit() else None
        if e is not None:
            if self.prev_energy is not None and dt > 0 and e >= self.prev_energy:
                s["cpu_power"] = round((e - self.prev_energy) / 1e6 / dt, 1)
            self.prev_energy = e
        # RAM and NVMe temperatures: asked from the devices themselves (slow, ~1-4 ms each) and slow to change
        if time.time() - self.slow_t > 5:
            self.slow_t = time.time()
            self.slow = {"dimm": [t / 1000 for t in (hwmon_value(p, "temp", index=1) for p in sorted(hw.get("spd5118", []) + hw.get("jc42", []))) if t],
                         "nvme": [t / 1000 for t in (hwmon_value(p, "temp", "Composite") for p in hw.get("nvme", [])) if t]}
        s.update(self.slow)
        return s

    # ---- top processes ----
    @staticmethod
    def proc_name(pid, comm):
        """Readable process name: the program from the command line (firefox, Game.exe ...)."""
        try:
            with open(f"/proc/{pid}/cmdline", "rb") as f:
                raw = f.read()
        except Exception:
            raw = b""
        if b"edgedeck/app.py" in raw or b"edgedeck/server/server.py" in raw:
            return "EdgeDeck"
        arg0 = raw.split(b"\0", 1)[0].decode(errors="ignore")
        arg0 = arg0.split(" --")[0].split(" -")[0]  # Electron writes the whole argv into argv[0]
        name = os.path.basename(arg0.replace("\\", "/")) if arg0 else ""
        if not name or name.endswith((".asar", ".js")) or name in WRAPPERS or name.startswith(("ld-linux", "python3.")):
            name = comm
        name = PROC_GROUPS.get(name, PROC_GROUPS.get(comm, name))
        return name[:22]

    def procs(self):
        if time.time() - self.procs_t < 2:
            return self.procs_last
        clk, page, ncpu = os.sysconf("SC_CLK_TCK"), os.sysconf("SC_PAGE_SIZE"), os.cpu_count() or 1
        elapsed = time.time() - self.procs_t if self.procs_t else 0
        cur, cpu_by, mem_by = {}, {}, {}
        for pid in os.listdir("/proc"):
            if not pid.isdigit():
                continue
            try:
                with open(f"/proc/{pid}/stat") as f:
                    st = f.read()
                comm = st[st.index("(") + 1:st.rindex(")")]
                rest = st[st.rindex(")") + 2:].split()
                ticks = int(rest[11]) + int(rest[12])
                with open(f"/proc/{pid}/statm") as f:
                    sm = f.read().split()
                private = (int(sm[1]) - int(sm[2])) * page
            except Exception:
                continue
            if private <= 0 and ticks == 0:
                continue  # kernel threads
            name = self.proc_names.get(pid) or self.proc_name(pid, comm)
            self.proc_names[pid] = name
            cur[pid] = ticks
            prev = self.prev_ticks.get(pid)
            if prev is not None and elapsed > 0:
                cpu_by[name] = cpu_by.get(name, 0) + (ticks - prev) / clk / elapsed * 100 / ncpu
            mem_by[name] = mem_by.get(name, 0) + max(0, private)
        self.proc_names = {p: n for p, n in self.proc_names.items() if p in cur}
        self.prev_ticks, self.procs_t = cur, time.time()
        top = lambda d: [{"name": k, "v": round(v, 1)} for k, v in sorted(d.items(), key=lambda x: -x[1])[:3]]
        self.procs_last = {"cpu": [x for x in top(cpu_by) if x["v"] >= 0.1], "mem": top(mem_by), "gpu": self.gpu_procs()}
        return self.procs_last

    def gpu_procs(self):
        if not self.has_nvidia:
            return []
        procs = nvml.processes()
        if procs is not None:
            by = {}
            for pid, (sm, mb) in procs.items():
                try:
                    with open(f"/proc/{pid}/comm") as f:
                        comm = f.read().strip()
                except OSError:
                    continue  # gone, or in another PID namespace
                a = by.setdefault(self.proc_name(str(pid), comm), [0.0, 0.0]); a[0] += sm; a[1] += mb
            rows = sorted(by.items(), key=lambda x: (-x[1][0], -x[1][1]))[:3]
            return [{"name": n[:22], "sm": v[0], "fb": v[1]} for n, v in rows]
        try:
            out = subprocess.run(["nvidia-smi", "pmon", "-c", "1", "-s", "um"], capture_output=True, text=True, timeout=3).stdout
        except Exception:
            return []
        by = {}
        for line in out.splitlines():
            p = line.split()
            if line.startswith("#") or len(p) < 11:
                continue
            sm = float(p[3]) if p[3].replace(".", "").isdigit() else 0.0
            fb = float(p[9]) if p[9].replace(".", "").isdigit() else 0.0
            name = self.proc_name(p[1], p[-1]) if p[1].isdigit() else p[-1]
            a = by.setdefault(name, [0.0, 0.0]); a[0] += sm; a[1] += fb
        rows = sorted(by.items(), key=lambda x: (-x[1][0], -x[1][1]))[:3]
        return [{"name": n[:22], "sm": v[0], "fb": v[1]} for n, v in rows]

    # ---- disks ----
    def disks(self):
        entries = self.get_config().get("disks")
        if not entries:
            if self.all_disks and (time.time() - getattr(self, "_all_t", 0) > 60 or not hasattr(self, "_all")):
                self._all, self._all_t = self.all_disks(), time.time()
            entries = [{"path": m["path"], "label": m.get("label")} for m in getattr(self, "_all", [])] or [{"path": "/", "label": "System"}]
        out, seen = [], set()
        for e in entries:
            mnt, label = (e.get("path"), e.get("label")) if isinstance(e, dict) else (e, None)
            try:
                st = os.statvfs(os.path.expanduser(mnt))
                key = os.stat(os.path.expanduser(mnt)).st_dev
            except Exception:
                continue
            total, free = st.f_blocks * st.f_frsize, st.f_bavail * st.f_frsize
            if key in seen or total < 2 * 1024 ** 3:  # same filesystem twice, or a tiny/virtual one
                continue
            seen.add(key)
            out.append({"mount": mnt, "label": label or mnt, "used": total - free, "total": total})
        return out

    def devices(self):
        if time.time() - self.dev_t > 10:  # charging changes should show up quickly
            self.dev_t = time.time()
            try:
                self.dev_last = devmod.all_devices()
            except Exception:
                pass
        return self.dev_last

    def loop(self):
        last = time.time()
        name = self.cpu_name()
        while True:
            now = time.time()
            dt, last = now - last, now
            try:
                total, cores = self.cpu()
                fmax, favg = self.cpu_freq()
                if now > self.full_until and self.data:
                    # nobody's looking at the system monitor: keep CPU/memory/network going (their graphs stay whole)
                    # and the devices (the battery card), skip sensors, the process list and the GPU's process list
                    d = dict(self.data, time=now, mem=self.mem(), net=self.net(dt), devices=self.devices(),
                             cpu=dict(self.data["cpu"], usage=total, cores=cores, freq_max=fmax, freq_avg=favg, load=os.getloadavg()))
                    with self.lock:
                        self.data = d
                    time.sleep(1)
                    continue
                d = {
                    "time": now,
                    "cpu": {"name": name, "usage": total, "cores": cores, "freq_max": fmax, "freq_avg": favg,
                            "load": os.getloadavg()},
                    "mem": self.mem(), "net": self.net(dt), "gpu": self.gpu_stats(), "sensors": self.sensors(dt),
                    "disks": self.disks(), "devices": self.devices(), "uptime": float(read("/proc/uptime", "0").split()[0]), "procs": self.procs(),
                }
                with self.lock:
                    self.data = d
            except Exception as ex:  # never let the sampler die
                print("sampler error:", ex, flush=True)
            time.sleep(1)
