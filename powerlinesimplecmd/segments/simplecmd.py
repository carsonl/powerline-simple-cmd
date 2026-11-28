# vim:fileencoding=utf-8:noet
"""Powerline segment for running and caching a shell command."""
from __future__ import absolute_import

import hashlib
import json
import os
import subprocess
import threading
import time

from powerline.theme import requires_segment_info

_cache = {}
_lock = threading.RLock()
_pending = set()


def _environment(segment_info, env):
    """Return the requesting shell environment when Powerline supplies it."""
    result = os.environ.copy()
    shell_env = (segment_info or {}).get('env') or (segment_info or {}).get('environment')
    if isinstance(shell_env, dict):
        result.update(shell_env)
    if env:
        result.update(env)
    return result


def _key(command, cwd, environment):
    material = json.dumps([command, cwd, sorted(environment.items())], sort_keys=True)
    return hashlib.sha256(material.encode('utf-8')).hexdigest()


def _file_signature(paths):
    signature = []
    for path in paths or ():
        try:
            stat = os.stat(os.path.expanduser(path))
            signature.append((path, stat.st_mtime_ns, stat.st_size, stat.st_ino))
        except OSError:
            signature.append((path, None))
    return tuple(signature)


def _run(command, timeout, cwd, environment):
    try:
        completed = subprocess.run(
            command, shell=True, check=False, stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL, universal_newlines=True, timeout=timeout,
            cwd=cwd, env=environment,
        )
        return completed.stdout.rstrip('\n') if completed.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def _refresh(key, command, timeout, cwd, environment, files):
    try:
        value = _run(command, timeout, cwd, environment)
        with _lock:
            _cache[key] = (time.monotonic(), value, _file_signature(files))
    finally:
        with _lock:
            _pending.discard(key)


def _field(value, field):
    if not field:
        return value
    try:
        data = json.loads(value)
        for part in field.split('.'):
            data = data[int(part)] if isinstance(data, list) else data[part]
        if isinstance(data, (dict, list)):
            return json.dumps(data, separators=(',', ':'))
        return '' if data is None else str(data)
    except (ValueError, TypeError, KeyError, IndexError):
        return None


@requires_segment_info
def cmd(pl=None, command="/bin/echo None", highlight_groups=None, timeout=2,
        refresh_interval=0, max_age=None, async_=False, json_field=None,
        files=None, env=None, segment_info=None, **kwargs):
    """Run a command, optionally caching/refreshing it asynchronously.

    ``files`` enables metadata polling for cache invalidation. Powerline renders
    request the segment on their own refresh schedule; no event watcher is used.
    """
    environment = _environment(segment_info, env)
    cwd = (segment_info or {}).get('cwd') or os.getcwd()
    key = _key(command, cwd, environment)
    now = time.monotonic()
    signature = _file_signature(files)
    with _lock:
        cached = _cache.get(key)
        if cached and files and cached[2] != signature:
            cached = None
            _cache.pop(key, None)
        if cached and now - cached[0] <= (max_age if max_age is not None else refresh_interval):
            value = cached[1]
            if refresh_interval and now - cached[0] >= refresh_interval and key not in _pending:
                _pending.add(key)
                threading.Thread(
                    target=_refresh,
                    args=(key, command, timeout, cwd, environment, files),
                    daemon=True,
                ).start()
        elif async_:
            value = cached[1] if cached and max_age is not None and now - cached[0] <= max_age else None
            if key not in _pending:
                _pending.add(key)
                threading.Thread(
                    target=_refresh,
                    args=(key, command, timeout, cwd, environment, files),
                    daemon=True,
                ).start()
        else:
            value = _run(command, timeout, cwd, environment)
            _cache[key] = (now, value, signature)
    value = _field(value, json_field)
    if value is None or not value.strip('\n'):
        return None
    return [{"contents": value, "highlight_groups": highlight_groups or ["window"]}]


def clear_cache():
    """Clear process-local cache (primarily useful to applications and tests)."""
    with _lock:
        _cache.clear()
        _pending.clear()
