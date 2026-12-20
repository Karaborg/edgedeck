"""Server health: CPU, memory, temperature, disk, load and uptime of your own machines
(a Raspberry Pi, a NAS, a home server…) over SSH or from a node_exporter address.

SSH runs one small read-only shell script (cat /proc/…, df, vcgencmd) on the device: nothing is
installed there. One SSH login is kept open for a few minutes (ControlMaster) so a password isn't
sent every few seconds. Devices are trusted on first connect and remembered in EdgeDeck's own
known_hosts file, so ~/.ssh is never touched. Passwords and keys stay in the plugin folder (0600).
"""
import json
import os
import re
import shutil
import subprocess
import threading
import time
import urllib.request
import uuid

POLL = 15
_state, _lock = {}, threading.Lock()
_cpu_prev = {}  # device id -> (idle, total) CPU seconds from node_exporter's last reading

REMOTE = r"""
echo "@@load"; cat /proc/loadavg
echo "@@ncpu"; nproc 2>/dev/null || grep -c ^processor /proc/cpuinfo
echo "@@stat1"; head -1 /proc/stat; sleep 1; echo "@@stat2"; head -1 /proc/stat
echo "@@mem"; grep -E '^(MemTotal|MemAvailable|SwapTotal|SwapFree):' /proc/meminfo
echo "@@temp"; for z in /sys/class/thermal/thermal_zone*/temp; do cat "$z" 2>/dev/null; done | sort -n | tail -1
echo "@@vc"; (vcgencmd measure_temp; vcgencmd get_throttled) 2>/dev/null
echo "@@disk"; df -P / 2>/dev/null | tail -1
echo "@@up"; cut -d' ' -f1 /proc/uptime
echo "@@host"; hostname
echo "@@os"; (. /etc/os-release 2>/dev/null && echo "$PRETTY_NAME") || uname -sr
echo "@@model"; tr -d '\0' < /proc/device-tree/model 2>/dev/null || uname -m
"""


# ---------- devices ----------
def _path(ctx, name="servers.json"):
    return os.path.join(ctx["data_dir"], name)


def _load(ctx):
    try:
        return json.load(open(_path(ctx)))
    except (OSError, ValueError):
        return []


def _save(ctx, devs):
    fd = os.open(_path(ctx) + ".tmp", os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w") as f:
        json.dump(devs, f)
    os.replace(_path(ctx) + ".tmp", _path(ctx))


def _public(d):
    return {k: d.get(k) for k in ("id", "name", "kind", "host", "user", "port", "url", "auth")}


# ---------- SSH ----------
def _control_dir():
    """Shared-connection sockets need a short path (Unix sockets max out at 108 bytes),
    so they live in the runtime dir rather than the plugin's deep data folder."""
    base = os.environ.get("XDG_RUNTIME_DIR") or "/tmp"
    path = os.path.join(base, f"edgedeck-ssh-{os.getuid()}")
    os.makedirs(path, mode=0o700, exist_ok=True)
    os.chmod(path, 0o700)
    return path


def _ssh(ctx, d, script, timeout=20):
    if not shutil.which("ssh"):
        raise RuntimeError("ssh isn't installed on this computer")
    data = ctx["data_dir"]
    os.makedirs(os.path.join(data, "ssh"), mode=0o700, exist_ok=True)
    opts = ["-o", "BatchMode=no" if d.get("auth") == "password" else "BatchMode=yes",
            "-o", "StrictHostKeyChecking=accept-new", "-o", f"UserKnownHostsFile={os.path.join(data, 'ssh', 'known_hosts')}",
            "-o", "ConnectTimeout=6", "-o", "ServerAliveInterval=10",
            "-o", "ControlMaster=auto", "-o", f"ControlPath={_control_dir()}/%C", "-o", "ControlPersist=300",
            "-p", str(d.get("port") or 22)]
    env = {**os.environ, "LC_ALL": "C"}
    if d.get("auth") == "key":
        key = os.path.join(data, "ssh", f"{d['id']}.key")
        if not os.path.exists(key):
            fd = os.open(key, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
            with os.fdopen(fd, "w") as f:
                f.write(d.get("key", "").strip() + "\n")
        opts += ["-i", key, "-o", "IdentitiesOnly=yes", "-o", "PreferredAuthentications=publickey"]
    elif d.get("auth") == "password":
        askpass = os.path.join(data, "ssh", "askpass.sh")
        if not os.path.exists(askpass):
            fd = os.open(askpass, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o700)
            with os.fdopen(fd, "w") as f:
                f.write('#!/bin/sh\nprintf "%s\\n" "$EDGEDECK_SSH_PASSWORD"\n')
        env.update(SSH_ASKPASS=askpass, SSH_ASKPASS_REQUIRE="force", DISPLAY=env.get("DISPLAY", ":0"),
                   EDGEDECK_SSH_PASSWORD=d.get("password", ""))
        opts += ["-o", "PreferredAuthentications=password,keyboard-interactive", "-o", "NumberOfPasswordPrompts=1",
                 "-o", "PubkeyAuthentication=no"]
    target = f"{d['user']}@{d['host']}" if d.get("user") else d["host"]
    r = subprocess.run(["ssh", *opts, "--", target, "sh -s"], input=script, capture_output=True, text=True,
                       timeout=timeout, env=env)
    if r.returncode != 0 and not r.stdout:
        msg = (r.stderr or "").strip().splitlines()
        msg = msg[-1] if msg else f"ssh failed ({r.returncode})"
        if "Permission denied" in msg:
            msg = "the device refused the login (user, password or key)"
        elif "Could not resolve" in msg or "No route" in msg or "timed out" in msg:
            msg = "can't reach the device"
        raise ConnectionError(msg)
    return r.stdout


def _parse_ssh(out):
    sec, cur = {}, None
    for line in out.splitlines():
        if line.startswith("@@"):
            cur = line[2:]
            sec[cur] = []
        elif cur:
            sec[cur].append(line)
    g = lambda k: sec.get(k, [])

    def cpu_ticks(lines):
        p = (lines[0].split() if lines else [])[1:]
        v = list(map(int, p[:8])) if p else [0]
        return sum(v), (v[3] + v[4]) if len(v) > 4 else 0
    t1, i1 = cpu_ticks(g("stat1"))
    t2, i2 = cpu_ticks(g("stat2"))
    cpu = round(100 * (1 - (i2 - i1) / (t2 - t1)), 1) if t2 > t1 else None
    mem = {l.split(":")[0]: int(l.split()[1]) * 1024 for l in g("mem") if ":" in l}
    temp = None
    t = g("temp")
    if t and t[0].strip().lstrip("-").isdigit():
        temp = int(t[0]) / 1000
    throttled = None
    for l in g("vc"):
        m = re.search(r"temp=([\d.]+)", l)
        if m:
            temp = float(m.group(1))
        m = re.search(r"throttled=0x([0-9a-fA-F]+)", l)
        if m:
            throttled = int(m.group(1), 16)
    disk = (g("disk") or [""])[0].split()
    load = (g("load") or [""])[0].split()
    return {
        "cpu": cpu, "cores": int((g("ncpu") or ["0"])[0] or 0),
        "load": [float(x) for x in load[:3]] if len(load) >= 3 else None,
        "mem_total": mem.get("MemTotal"), "mem_used": (mem["MemTotal"] - mem["MemAvailable"]) if "MemAvailable" in mem else None,
        "swap_total": mem.get("SwapTotal"), "swap_used": (mem.get("SwapTotal", 0) - mem.get("SwapFree", 0)),
        "temp": temp, "throttled": throttled,
        "disk_total": int(disk[1]) * 1024 if len(disk) > 3 and disk[1].isdigit() else None,
        "disk_used": int(disk[2]) * 1024 if len(disk) > 3 and disk[2].isdigit() else None,
        "uptime": float((g("up") or ["0"])[0] or 0), "hostname": (g("host") or [""])[0],
        "os": (g("os") or [""])[0], "model": (g("model") or [""])[0],
    }


# ---------- node_exporter ----------
def _node_exporter(d, first=True):
    text = urllib.request.urlopen(urllib.request.Request(d["url"], headers={"User-Agent": "EdgeDeck-servers"}), timeout=8).read().decode()
    def metric(name, labels=None):
        out = []
        for line in text.splitlines():
            if line.startswith(name + "{") or line.startswith(name + " "):
                if labels and not all(f'{k}="{v}"' in line for k, v in labels.items()):
                    continue
                try:
                    out.append(float(line.rsplit(" ", 1)[1]))
                except ValueError:
                    pass
        return out
    idle = sum(metric("node_cpu_seconds_total", {"mode": "idle"}))
    total = sum(metric("node_cpu_seconds_total"))
    # CPU % needs two readings; the device list is re-read every poll, so keep the last one here
    prev = _cpu_prev.get(d["id"])
    cpu = None
    if prev and total > prev[1]:
        cpu = round(100 * (1 - (idle - prev[0]) / (total - prev[1])), 1)
    _cpu_prev[d["id"]] = (idle, total)
    if cpu is None and first:  # first look at this device: take a second reading so CPU shows right away
        time.sleep(1.5)
        return _node_exporter(d, first=False)
    temps = metric("node_hwmon_temp_celsius") + metric("node_thermal_zone_temp")
    mt, ma = (metric("node_memory_MemTotal_bytes") or [None])[0], (metric("node_memory_MemAvailable_bytes") or [None])[0]
    fs_s = (metric("node_filesystem_size_bytes", {"mountpoint": "/"}) or [None])[0]
    fs_a = (metric("node_filesystem_avail_bytes", {"mountpoint": "/"}) or [None])[0]
    boot = (metric("node_boot_time_seconds") or [None])[0]
    return {"cpu": cpu, "cores": len(metric("node_cpu_seconds_total", {"mode": "idle"})),
            "load": [(metric(f"node_load{n}") or [0])[0] for n in (1, 5, 15)],
            "mem_total": mt, "mem_used": (mt - ma) if mt and ma else None, "swap_total": None, "swap_used": None,
            "temp": max(temps) if temps else None, "throttled": None,
            "disk_total": fs_s, "disk_used": (fs_s - fs_a) if fs_s and fs_a else None,
            "uptime": (time.time() - boot) if boot else None, "hostname": "", "os": "", "model": ""}


# ---------- polling ----------
def _poll(ctx, d):
    try:
        data = _node_exporter(d) if d.get("kind") == "node_exporter" else _parse_ssh(_ssh(ctx, d, REMOTE))
        res = {"ok": True, "data": data, "t": time.time(), "fails": 0}
    except Exception as ex:
        old = _state.get(d["id"], {})
        res = {**old, "ok": False, "error": str(ex), "t": time.time(), "fails": old.get("fails", 0) + 1}
    with _lock:
        _state[d["id"]] = {**res, "busy": False}


def status(ctx):
    devs = _load(ctx)
    now = time.time()
    for d in devs:
        s = _state.get(d["id"], {})
        if not s.get("busy") and now - s.get("t", 0) > POLL:
            with _lock:
                _state[d["id"]] = {**s, "busy": True}
            threading.Thread(target=_poll, args=(ctx, d), daemon=True).start()
    with _lock:
        return [{**_public(d), "state": {k: v for k, v in _state.get(d["id"], {}).items() if k != "busy"}} for d in devs]


def alerts(ctx):
    """A popup when a device stops answering (twice in a row) or runs hot."""
    gone = set(json.load(open(_path(ctx, "dismissed.json")))) if os.path.exists(_path(ctx, "dismissed.json")) else set()
    for d in status(ctx):
        s = d["state"]
        if s.get("fails", 0) >= 2:
            aid = f"down:{d['id']}:{int(s.get('t', 0) // 3600)}"
            if aid not in gone:
                return [{"id": aid, "icon": "🖥️", "accent": "#f87171", "title": f"{d['name']} isn't answering",
                         "text": s.get("error", ""), "actions": [{"id": "ok", "label": "OK"}]}]
        t = (s.get("data") or {}).get("temp")
        if s.get("ok") and t and t >= 80:
            aid = f"hot:{d['id']}:{int(s.get('t', 0) // 3600)}"
            if aid not in gone:
                return [{"id": aid, "icon": "🌡️", "accent": "#fbbf24", "title": f"{d['name']} is hot", "text": f"{t:.0f} °C",
                         "actions": [{"id": "ok", "label": "OK"}]}]
    return []


def handle(action, payload, ctx):
    devs = _load(ctx)
    if action == "status":
        return status(ctx)
    if action == "add":
        kind = "node_exporter" if payload.get("kind") == "node_exporter" else "ssh"
        d = {"id": uuid.uuid4().hex[:8], "name": (str(payload.get("name") or payload.get("host") or "Device"))[:30], "kind": kind}
        if kind == "node_exporter":
            url = str(payload.get("url", "")).strip()
            if not re.match(r"^https?://", url):
                url = f"http://{url}"
            if not re.search(r":\d+", url.split("//", 1)[1]):
                url = url.rstrip("/") + ":9100"
            d["url"] = url if url.endswith("/metrics") else url.rstrip("/") + "/metrics"
            _node_exporter(dict(d))  # test it
        else:
            d.update(host=str(payload.get("host", "")).strip(), user=str(payload.get("user", "")).strip(),
                     port=int(payload.get("port") or 22), auth=payload.get("auth") if payload.get("auth") in ("password", "key") else "agent")
            if not d["host"]:
                raise ValueError("enter the device's address")
            # an address or user starting with "-" would reach ssh as an option (e.g. -oProxyCommand)
            if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9._:\[\]%-]{0,252}", d["host"]):
                raise ValueError("that address doesn't look right")
            if d["user"] and not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9._-]{0,63}", d["user"]):
                raise ValueError("that user name doesn't look right")
            if not 0 < d["port"] < 65536:
                raise ValueError("the port is a number from 1 to 65535")
            if d["auth"] == "password":
                d["password"] = str(payload.get("password", ""))
            if d["auth"] == "key":
                d["key"] = str(payload.get("key", ""))
                if "PRIVATE KEY" not in d["key"]:
                    raise ValueError("that file doesn't look like an SSH private key")
            _parse_ssh(_ssh(ctx, d, REMOTE))  # test it before saving
        devs.append(d)
        _save(ctx, devs)
        return {"ok": True}
    if action == "remove":
        devs = [d for d in devs if d["id"] != payload.get("id")]
        _save(ctx, devs)
        key = os.path.join(ctx["data_dir"], "ssh", f"{payload.get('id')}.key")
        if os.path.exists(key):
            os.remove(key)
        _state.pop(payload.get("id"), None)
        return {"ok": True}
    if action == "alert":
        p = _path(ctx, "dismissed.json")
        gone = set(json.load(open(p))) if os.path.exists(p) else set()
        gone.add(str(payload.get("alert")))
        json.dump(sorted(gone)[-200:], open(p, "w"))
        return {"ok": True}
    raise ValueError("unknown action")
