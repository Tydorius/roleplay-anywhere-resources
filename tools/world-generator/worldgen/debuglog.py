"""debuglog: the per-run debug log, ``<out_dir>/debug.log``.

One event per line, ``HH:MM:SS.mmm event key=value ...``, values with spaces
quoted, and every line flushed as it is written — a hung run's log ends at
whatever it last finished. ``start`` truncates any earlier log and writes the
header; ``log`` and ``write`` are silent no-ops until one runs and never raise
(a logging failure must not fail a run); ``stop`` ends the run's log.

Each line opens, appends and closes, rather than holding one file for the
run: a run that raises never leaks a handle (Windows refuses to delete a
folder holding one, which would break a test's temp dir), and the editor can
still append the traceback after the generator gave up. The current log's
path sits behind a lock (one job thread, but cheap to be safe).
"""
import os
import platform
import threading
from datetime import datetime

_lock = threading.Lock()
_path = None            # the current run's debug.log, or None


def start(out_dir, header_lines):
    """Truncate ``<out_dir>/debug.log`` and write the header: the started
    stamp and the python line, then the caller's ``header_lines`` — pairs of
    ``(key, value)``, a None value skipped. Creates ``out_dir`` when missing;
    a log that cannot be opened is simply absent and ``log`` no-ops."""
    global _path
    stop()
    d = str(out_dir)
    path = os.path.join(d, "debug.log")
    try:
        os.makedirs(d, exist_ok=True)
        with open(path, "w", encoding="utf-8", newline="\n") as f:
            f.write(_stamped("started " + fmt(datetime.now().strftime("%Y-%m-%d %H:%M:%S"))))
            f.write(_stamped("python " + fmt(
                f"{platform.python_version()} ({platform.platform()})")))
            for key, value in header_lines:
                if value is None:
                    continue
                f.write(_stamped(f"{key}={fmt(value)}"))
            f.flush()
    except OSError:
        return
    with _lock:
        _path = path


def log(event, **kv):
    """Append one event line: ``event key=value ...``. A no-op with no log
    started, and it never raises."""
    parts = [str(event)] + [f"{k}={fmt(v)}" for k, v in kv.items()]
    write(" ".join(parts))


def write(text):
    """Append one already-formed line (the timestamp is still prepended);
    the same no-op and never-raise rules as :func:`log`."""
    with _lock:
        path = _path
    if path is None:
        return
    try:
        with open(path, "a", encoding="utf-8", newline="\n") as f:
            f.write(_stamped(text))
            f.flush()
    except OSError:
        pass


def stop():
    """End the current run's log; ``log`` and ``write`` no-op afterwards."""
    global _path
    with _lock:
        _path = None


def fmt(value):
    """One value as it appears after an ``=``: true/false for bools,
    ``{key: value, ...}`` for dicts, quoted when it has spaces."""
    if isinstance(value, bool):
        text = "true" if value else "false"
    elif isinstance(value, dict):
        text = "{" + ", ".join(f"{k}: {fmt(v)}" for k, v in value.items()) + "}"
    else:
        text = str(value)
    return f'"{text}"' if " " in text else text


def _stamped(text):
    return f"{datetime.now().strftime('%H:%M:%S.%f')[:-3]} {text}\n"
