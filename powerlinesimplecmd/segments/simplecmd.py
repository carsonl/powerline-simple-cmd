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
_FAILED = object()


def _environment(segment_info, env):
    """Return the requesting shell environment when Powerline supplies it."""
    result = os.environ.copy()
    shell_env = ((segment_info or {}).get('environ') or (segment_info or {}).get('env')
        or (segment_info or {}).get('environment'))

    if isinstance(shell_env, dict):
        result.update(shell_env)
    if env:
        result.update(env)
    return result


def _key(command, cwd, environment, timeout, files):
    material = json.dumps(
        [command, cwd, timeout, files, sorted(environment.items())], sort_keys=True
    )
    return hashlib.sha256(material.encode('utf-8')).hexdigest()


def _resolve_files(files, files_from_env, files_fallback, environment, cwd):
    variables = [files_from_env] if isinstance(files_from_env, str) else (files_from_env or ())
    env_paths = []
    for variable in variables:
        value = environment.get(variable, '')
        if value:
            env_paths.extend(path for path in value.split(os.pathsep) if path)
    paths = env_paths if env_paths else (files_fallback or files or ())
    home = environment.get('HOME') or os.path.expanduser('~')
    expanded = []
    for path in paths:
        if path == '~':
            path = home
        elif path.startswith('~/'):
            path = os.path.join(home, path[2:])
        if not os.path.isabs(path):
            path = os.path.join(cwd, path)
        expanded.append(os.path.normpath(path))
    return list(dict.fromkeys(expanded))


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
        return completed.stdout.rstrip('\n') if completed.returncode == 0 else _FAILED
    except (OSError, subprocess.TimeoutExpired):
        return _FAILED


def _refresh(key, command, timeout, cwd, environment, files):
    try:
        value = _run(command, timeout, cwd, environment)
        if value is not _FAILED:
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
        files=None, files_from_env=None, files_fallback=None, placeholder=None,
        loading_placeholder=None, env=None, segment_info=None, **kwargs):
    """Run a command, optionally caching/refreshing it asynchronously.

    Highlight groups used: ``window``

    ``files`` and ``files_from_env`` enable metadata polling for invalidation.
    Powerline renders request the segment on their own refresh schedule.
    """
    environment = _environment(segment_info, env)
    cwd = (segment_info or {}).get('cwd') or os.getcwd()
    files = _resolve_files(files, files_from_env, files_fallback, environment, cwd)
    key = _key(command, cwd, environment, timeout, files)
    now = time.monotonic()
    signature = _file_signature(files)
    placeholder = loading_placeholder if loading_placeholder is not None else placeholder
    value = _FAILED
    with _lock:
        cached = _cache.get(key)
        invalidated = bool(cached and files and cached[2] != signature)
        age = now - cached[0] if cached else None
        allowed_age = max_age if max_age is not None else refresh_interval
        if cached and async_:
            if age <= allowed_age:
                value = cached[1]
            if (invalidated or age >= refresh_interval) and key not in _pending:
                _pending.add(key)
                threading.Thread(
                    target=_refresh,
                    args=(key, command, timeout, cwd, environment, files),
                    daemon=True,
                ).start()
        elif cached and not invalidated and age <= refresh_interval:
            value = cached[1]
        elif async_:
            if key not in _pending:
                _pending.add(key)
                threading.Thread(
                    target=_refresh,
                    args=(key, command, timeout, cwd, environment, files),
                    daemon=True,
                ).start()
        else:
            result = _run(command, timeout, cwd, environment)
            if result is not _FAILED:
                value = result
                _cache[key] = (now, result, signature)
            elif cached and age <= allowed_age:
                value = cached[1]
    if value is _FAILED:
        value = placeholder if async_ else None
    value = _field(value, json_field)
    if value is None or not value.strip('\n'):
        return None
    return [{"contents": value, "highlight_groups": highlight_groups or ["window"]}]


def clear_cache():
    """Clear process-local cache (primarily useful to applications and tests)."""
    with _lock:
        _cache.clear()
        _pending.clear()
