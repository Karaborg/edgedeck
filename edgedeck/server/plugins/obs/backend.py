"""OBS remote control over obs-websocket v5 (built into OBS 28+).

Port and password come from OBS's own settings file, so there's nothing to set up as long as
Tools → WebSocket Server Settings → "Enable WebSocket server" is on. Standard library only:
a tiny WebSocket client (RFC 6455, text frames) lives at the bottom of this file."""
import base64
import glob
import hashlib
import json
import os
import shutil
import socket
import struct
import subprocess
import threading
import time
import uuid

HOME = os.path.expanduser("~")
OBS_CONFIGS = [f"{HOME}/.var/app/com.obsproject.Studio/config/obs-studio", f"{HOME}/.config/obs-studio"]


def obs_settings():
    for base in OBS_CONFIGS:
        try:
            with open(os.path.join(base, "plugin_config", "obs-websocket", "config.json")) as f:
                c = json.load(f)
            return {"enabled": c.get("server_enabled", False), "port": int(c.get("server_port", 4455)),
                    "password": c.get("server_password", "") if c.get("auth_required", True) else ""}
        except (OSError, ValueError):
            continue
    return {"enabled": None, "port": 4455, "password": ""}


class OBS:
    def __init__(self):
        self.ws, self.lock, self.audio, self.audio_t = None, threading.Lock(), [], 0

    def connect(self):
        s = obs_settings()
        ws = WebSocket("127.0.0.1", s["port"])
        hello = ws.recv_json()
        ident = {"rpcVersion": 1, "eventSubscriptions": 0}
        auth = (hello.get("d") or {}).get("authentication")
        if auth:
            secret = base64.b64encode(hashlib.sha256((s["password"] + auth["salt"]).encode()).digest())
            ident["authentication"] = base64.b64encode(hashlib.sha256(secret + auth["challenge"].encode()).digest()).decode()
        ws.send_json({"op": 1, "d": ident})
        res = ws.recv_json()
        if res.get("op") != 2:
            ws.close()
            raise PermissionError("OBS refused the connection (wrong WebSocket password?)")
        self.ws = ws

    def request(self, kind, data=None):
        with self.lock:
            for attempt in (1, 2):
                try:
                    if not self.ws:
                        self.connect()
                    rid = uuid.uuid4().hex[:8]
                    self.ws.send_json({"op": 6, "d": {"requestType": kind, "requestId": rid, "requestData": data or {}}})
                    while True:
                        m = self.ws.recv_json()
                        if m.get("op") == 7 and m["d"].get("requestId") == rid:
                            st = m["d"].get("requestStatus", {})
                            if not st.get("result"):
                                raise RuntimeError(st.get("comment") or f"OBS said no ({st.get('code')})")
                            return m["d"].get("responseData") or {}
                except (OSError, ConnectionError, ValueError):
                    if self.ws:
                        self.ws.close()
                    self.ws = None
                    if attempt == 2:
                        raise

    def try_request(self, kind, data=None):
        try:
            return self.request(kind, data)
        except RuntimeError:
            return None


OBSC = OBS()

# ---------- live audio levels ----------
# A second connection subscribed to InputVolumeMeters (a high-volume event OBS sends ~20x a second).
METERS = {"levels": {}, "t": 0, "thread": None, "want": 0}
INPUT_VOLUME_METERS = 1 << 16


def _meter_loop():
    while time.time() - METERS["want"] < 15:  # stop listening when nobody has asked for a while
        try:
            s = obs_settings()
            ws = WebSocket("127.0.0.1", s["port"])
            hello = ws.recv_json()
            ident = {"rpcVersion": 1, "eventSubscriptions": INPUT_VOLUME_METERS}
            auth = (hello.get("d") or {}).get("authentication")
            if auth:
                secret = base64.b64encode(hashlib.sha256((s["password"] + auth["salt"]).encode()).digest())
                ident["authentication"] = base64.b64encode(hashlib.sha256(secret + auth["challenge"].encode()).digest()).decode()
            ws.send_json({"op": 1, "d": ident})
            ws.sock.settimeout(3)
            while time.time() - METERS["want"] < 15:
                m = ws.recv_json()
                if m.get("op") == 5 and m["d"].get("eventType") == "InputVolumeMeters":
                    lv = {}
                    for inp in m["d"]["eventData"].get("inputs", []):
                        peaks = [ch[1] for ch in inp.get("inputLevelsMul") or [] if len(ch) > 1]
                        lv[inp.get("inputName")] = max(peaks) if peaks else 0.0
                    METERS["levels"], METERS["t"] = lv, time.time()
            ws.close()
        except Exception:
            time.sleep(2)
    METERS["thread"] = None


def levels():
    """Peak level per audio input, 0..1 on a dB scale (-60 dB = 0, 0 dB = 1)."""
    import math
    METERS["want"] = time.time()
    if not METERS["thread"] and running():
        METERS["thread"] = threading.Thread(target=_meter_loop, daemon=True)
        METERS["thread"].start()
    if time.time() - METERS["t"] > 1:
        return {}
    out = {}
    for name, mul in METERS["levels"].items():
        db = 20 * math.log10(mul) if mul > 0 else -100
        out[name] = round(max(0.0, min(1.0, (db + 60) / 60)), 3)
    return out


def running():
    try:
        out = subprocess.run(["pgrep", "-x", "obs"], capture_output=True, timeout=3)
        return out.returncode == 0
    except Exception:
        return False


def launch():
    for f in glob.glob(f"{OBS_CONFIGS[0]}/.sentinel/run_*") + glob.glob(f"{OBS_CONFIGS[1]}/.sentinel/run_*"):
        try:
            os.remove(f)  # leftovers after a crash make OBS ask about safe mode
        except OSError:
            pass
    fl = subprocess.run(["flatpak", "list", "--app", "--columns=application"], capture_output=True, text=True).stdout.split()
    cmd = ["flatpak", "run", "com.obsproject.Studio"] if "com.obsproject.Studio" in fl else ["obs"] if shutil.which("obs") else None
    if not cmd:
        raise LookupError("OBS isn't installed")
    subprocess.Popen(cmd, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, start_new_session=True)


def audio_inputs():
    """Inputs that have audio (cached for 10 s; GetInputMute only works on those)."""
    if time.time() - OBSC.audio_t > 10:
        names = [i["inputName"] for i in OBSC.request("GetInputList").get("inputs", [])]
        OBSC.audio = [n for n in names if OBSC.try_request("GetInputMute", {"inputName": n}) is not None]
        OBSC.audio_t = time.time()
    return OBSC.audio


def status(with_preview):
    if not running():
        s = obs_settings()
        return {"connected": False, "running": False, "ws_enabled": s["enabled"]}
    try:
        rec = OBSC.request("GetRecordStatus")
        stream = OBSC.request("GetStreamStatus")
        scenes = OBSC.request("GetSceneList")
        stats = OBSC.request("GetStats")
    except PermissionError as ex:
        return {"connected": False, "running": True, "error": str(ex)}
    except Exception:
        return {"connected": False, "running": True, "ws_enabled": obs_settings()["enabled"]}
    current = scenes.get("currentProgramSceneName")
    out = {
        "connected": True, "running": True,
        "record": {"active": rec.get("outputActive"), "paused": rec.get("outputPaused"), "time": rec.get("outputTimecode", "")[:8]},
        "stream": {"active": stream.get("outputActive"), "time": stream.get("outputTimecode", "")[:8],
                   "skipped": stream.get("outputSkippedFrames", 0), "total": stream.get("outputTotalFrames", 0)},
        "scenes": [s["sceneName"] for s in reversed(scenes.get("scenes", []))], "current": current,
        "audio": [{"name": n, "muted": (OBSC.try_request("GetInputMute", {"inputName": n}) or {}).get("inputMuted"),
                   "db": round((OBSC.try_request("GetInputVolume", {"inputName": n}) or {}).get("inputVolumeDb", 0), 1)} for n in audio_inputs()],
        # the current scene's sources, top first as OBS lists them, with the eye (shown or hidden)
        "sources": [{"id": i.get("sceneItemId"), "name": i.get("sourceName", ""), "on": bool(i.get("sceneItemEnabled")), "kind": i.get("inputKind") or ""}
                    for i in reversed((OBSC.try_request("GetSceneItemList", {"sceneName": current}) or {}).get("sceneItems", []))] if current else [],
        "vcam": bool((OBSC.try_request("GetVirtualCamStatus") or {}).get("outputActive")),
        "stats": {"cpu": round(stats.get("cpuUsage", 0), 1), "fps": round(stats.get("activeFps", 0)),
                  "render_skipped": stats.get("renderSkippedFrames", 0), "render_total": stats.get("renderTotalFrames", 0)},
    }
    if with_preview and current:
        shot = OBSC.try_request("GetSourceScreenshot", {"sourceName": current, "imageFormat": "jpg", "imageWidth": 640,
                                                        "imageCompressionQuality": 70})
        out["preview"] = (shot or {}).get("imageData")
    return out


def handle(action, payload, ctx):
    if action == "status":
        return status(bool(payload.get("preview")))
    if action == "levels":
        return levels()
    if action == "launch":
        launch()
        return {"ok": True}
    simple = {"record_start": "StartRecord", "record_stop": "StopRecord", "record_pause": "ToggleRecordPause",
              "stream_start": "StartStream", "stream_stop": "StopStream", "vcam_start": "StartVirtualCam", "vcam_stop": "StopVirtualCam"}
    if action in simple:
        OBSC.request(simple[action])
    elif action == "scene":
        OBSC.request("SetCurrentProgramScene", {"sceneName": str(payload.get("name", ""))})
    elif action == "mute":
        OBSC.request("ToggleInputMute", {"inputName": str(payload.get("name", ""))})
    elif action == "volume":  # the mixer's fader, in dB like OBS (-100 is silent, 0 is full)
        db = max(-100.0, min(0.0, float(payload.get("db", 0))))
        OBSC.request("SetInputVolume", {"inputName": str(payload.get("name", "")), "inputVolumeDb": db})
        return {"ok": True}
    elif action == "source":  # the eye beside a source in the current scene
        OBSC.request("SetSceneItemEnabled", {"sceneName": str(payload.get("scene", "")), "sceneItemId": int(payload.get("id", 0)),
                                             "sceneItemEnabled": bool(payload.get("on"))})
    else:
        raise ValueError("unknown action")
    time.sleep(0.15)
    return status(False)


# ---------- minimal WebSocket client (text frames, client masking, ping/pong) ----------
class WebSocket:
    def __init__(self, host, port, timeout=5):
        self.sock = socket.create_connection((host, port), timeout=timeout)
        key = base64.b64encode(os.urandom(16)).decode()
        self.sock.sendall((f"GET / HTTP/1.1\r\nHost: {host}:{port}\r\nUpgrade: websocket\r\nConnection: Upgrade\r\n"
                           f"Sec-WebSocket-Key: {key}\r\nSec-WebSocket-Version: 13\r\nSec-WebSocket-Protocol: obswebsocket.json\r\n\r\n").encode())
        head = b""
        while b"\r\n\r\n" not in head:
            chunk = self.sock.recv(4096)
            if not chunk:
                raise ConnectionError("closed during handshake")
            head += chunk
        head, self.buf = head.split(b"\r\n\r\n", 1)
        if b" 101 " not in head.split(b"\r\n")[0]:
            raise ConnectionError("no WebSocket upgrade")

    def _read(self, n):
        while len(self.buf) < n:
            chunk = self.sock.recv(65536)
            if not chunk:
                raise ConnectionError("closed")
            self.buf += chunk
        out, self.buf = self.buf[:n], self.buf[n:]
        return out

    def _send(self, opcode, payload):
        hdr = bytearray([0x80 | opcode])
        n = len(payload)
        hdr += bytes([0x80 | n]) if n < 126 else bytes([0x80 | 126]) + struct.pack("!H", n) if n < 65536 else bytes([0x80 | 127]) + struct.pack("!Q", n)
        mask = os.urandom(4)
        self.sock.sendall(bytes(hdr) + mask + bytes(b ^ mask[i % 4] for i, b in enumerate(payload)))

    def send_json(self, obj):
        self._send(0x1, json.dumps(obj).encode())

    def recv_json(self):
        data = b""
        while True:
            b1, b2 = self._read(2)
            op, n = b1 & 0x0F, b2 & 0x7F
            if n == 126:
                n = struct.unpack("!H", self._read(2))[0]
            elif n == 127:
                n = struct.unpack("!Q", self._read(8))[0]
            mask = self._read(4) if b2 & 0x80 else None
            payload = self._read(n)
            if mask:
                payload = bytes(b ^ mask[i % 4] for i, b in enumerate(payload))
            if op == 0x9:      # ping
                self._send(0xA, payload)
                continue
            if op == 0x8:      # close
                raise ConnectionError("closed by OBS")
            data += payload
            if b1 & 0x80 and op in (0x0, 0x1, 0x2):
                return json.loads(data)

    def close(self):
        try:
            self.sock.close()
        except OSError:
            pass
