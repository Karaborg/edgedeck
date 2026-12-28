"""Small JSON files the service and its plugins keep, saved so that nothing gets lost.

The panel asks for several things at once, each in its own thread. So:
- change a file under its lock, reading it inside: `with store.lock(path): d = store.read(path, {}); ...; store.write(path, d)`
  (no network or other slow work in there: everyone else who needs the file waits)
- a file is replaced in one step, never half written, and only you can read it
- a damaged file is put aside as <name>.broken-<time>, so saving again doesn't wipe what was in it"""
import json
import os
import tempfile
import threading
import time

_locks, _guard = {}, threading.Lock()


def lock(path):
    """This file's lock (the same thread may take it again)."""
    with _guard:
        return _locks.setdefault(os.path.abspath(path), threading.RLock())


def _parse(path, kind):
    with open(path, encoding="utf-8") as f:
        data = json.load(f)
    if kind and not isinstance(data, kind):
        raise ValueError(f"expected {kind.__name__}")
    return data


def read(path, default=None, kind=None):
    """What's in the file, or `default` when there's none. kind: list or dict, anything else counts as damaged.
    A file that's there but can't be read (permissions, a disk error) raises: going on would overwrite it."""
    try:
        return _parse(path, kind)
    except FileNotFoundError:
        return default
    except ValueError:
        pass
    with lock(path):
        try:
            return _parse(path, kind)  # someone may have put it right meanwhile
        except FileNotFoundError:
            return default
        except ValueError as ex:
            aside = f"{path}.broken-{time.strftime('%Y%m%d-%H%M%S')}-{time.time_ns() % 1000000:06d}"
            os.replace(path, aside)
            print(f"{path} was damaged ({ex}), kept as {os.path.basename(aside)}", flush=True)
            return default


def write(path, data, sync=True, **options):
    """Replace the file in one step. sync=False skips waiting for the disk (for things that are easy to get again)."""
    folder = os.path.dirname(path)
    os.makedirs(folder, exist_ok=True)
    text = json.dumps(data, **options)
    fd, tmp = tempfile.mkstemp(dir=folder, prefix="." + os.path.basename(path) + "-")  # 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            if sync:
                f.flush()
                os.fsync(f.fileno())  # a power cut must not leave an empty file
        os.replace(tmp, path)
    except BaseException:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise
