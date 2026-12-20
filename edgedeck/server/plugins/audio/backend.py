"""Audio (PulseAudio / PipeWire via pactl): outputs and inputs with volume, mute and default;
apps (sink inputs) with volume, mute and which output they play on."""
import json
import os
import re
import subprocess

ENV = {**os.environ, "LC_ALL": "C"}


def _run(*args, timeout=4):
    r = subprocess.run(["pactl", *args], capture_output=True, text=True, timeout=timeout, env=ENV)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or "pactl failed").strip().splitlines()[-1])
    return r.stdout


def _json(kind):
    try:
        return json.loads(_run("-f", "json", "list", kind))
    except ValueError:
        return []


def _descriptions(kind):
    """{name: description} from the text output: the JSON output turns non-ASCII names into (null)."""
    out, name = {}, None
    for line in _run("list", kind).splitlines():
        s = line.strip()
        if s.startswith("Name: "):
            name = s[6:]
        elif s.startswith("Description: ") and name:
            out[name] = s[13:]
    return out


def _nice(label):
    """'AD103 High Definition Audio Controller Digital Stereo (HDMI) [Odyssey G80SD]' -> 'Odyssey G80SD (HDMI)';
    drop channel words in English and the common translations PipeWire uses."""
    m = re.search(r"\[([^\]]+)\]\s*$", label)
    if m:
        kind = re.search(r"\((HDMI|DisplayPort|DP)[^)]*\)", label)
        return m.group(1) + (f" ({kind.group(1)})" if kind else "")
    words = r"(Analog|Digital|Sayısal|Analogique|Numérique|Digitale?)?\s*(Stereo|Mono|Surround \d\.\d|Tek Kanallı|Çift Kanallı|Stéréo)"
    return re.sub(r"\s+" + words + r"\s*$", "", label).strip() or label


def _vol(v):
    try:
        return int(next(iter(v.values()))["value_percent"].rstrip("%"))
    except Exception:
        return 0


def state():
    default_sink, default_src = _run("get-default-sink").strip(), _run("get-default-source").strip()
    sd, srd = _descriptions("sinks"), _descriptions("sources")

    def dev(d, descs, default):
        ports = {p.get("name"): p for p in d.get("ports", [])}
        port = ports.get(d.get("active_port")) or {}
        name = d.get("name", "")
        label = descs.get(name) or d.get("description") or name
        return {"index": d["index"], "name": name, "label": _nice(label),
                "volume": _vol(d.get("volume", {})), "muted": bool(d.get("mute")), "default": name == default,
                "unplugged": port.get("availability") == "not available"}
    sinks = [dev(s, sd, default_sink) for s in _json("sinks")]
    sources = [dev(s, srd, default_src) for s in _json("sources") if not s.get("name", "").endswith(".monitor")]
    apps = []
    for i in _json("sink-inputs"):
        p = i.get("properties", {})
        name = p.get("application.name") or p.get("application.process.binary") or p.get("media.name") or "App"
        if p.get("application.id") in ("org.PulseAudio.pavucontrol",) or name in ("speech-dispatcher",):
            continue
        apps.append({"index": i["index"], "name": name, "media": p.get("media.name", "") if p.get("media.name") != name else "",
                     "volume": _vol(i.get("volume", {})), "muted": bool(i.get("mute")), "sink": i.get("sink")})
    return {"sinks": sinks, "sources": sources, "apps": apps}


def handle(action, payload, ctx):
    kind = payload.get("kind")
    target = str(payload.get("target", ""))
    cmds = {"sink": "sink", "source": "source", "app": "sink-input"}
    if action == "state":
        return state()
    if kind not in cmds or not re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.:@+-]{0,200}", target):
        raise ValueError("unknown device")  # never pass something that pactl could read as an option
    if action == "move" and not str(payload.get("sink", "")).isdigit():
        raise ValueError("unknown output")
    if action == "volume":
        v = max(0, min(150, int(payload.get("value", 0))))
        _run(f"set-{cmds[kind]}-volume", target, f"{v}%")
    elif action == "mute":
        _run(f"set-{cmds[kind]}-mute", target, "toggle")
    elif action == "default":
        _run(f"set-default-{cmds[kind]}", target)
        if kind == "sink" and payload.get("move_apps"):  # bring playing apps along to the new output
            for a in state()["apps"]:
                _run("move-sink-input", str(a["index"]), target)
    elif action == "move":
        _run("move-sink-input", target, str(payload.get("sink", "")))
    else:
        raise ValueError("unknown action")
    return state()
