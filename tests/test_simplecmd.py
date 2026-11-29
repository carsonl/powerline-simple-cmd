import importlib.util
import json
import os
import time
from unittest import mock

_MODULE_PATH = os.path.join(
    os.path.dirname(__file__), '..', 'powerlinesimplecmd', 'segments', 'simplecmd.py'
)
_SPEC = importlib.util.spec_from_file_location('simplecmd_under_test', _MODULE_PATH)
simplecmd = importlib.util.module_from_spec(_SPEC)
_SPEC.loader.exec_module(simplecmd)


def setup_function():
    simplecmd.clear_cache()


def test_default_compatibility_and_highlight():
    assert simplecmd.cmd(command="printf 'hello\\n'") == [
        {'contents': 'hello', 'highlight_groups': ['window']}]
    assert simplecmd.cmd(command="printf 'x'", highlight_groups=['custom']) == [
        {'contents': 'x', 'highlight_groups': ['custom']}]
    assert simplecmd.cmd(command="printf '\\n'") is None


def test_nonzero_and_timeout_return_nothing():
    assert simplecmd.cmd(command='exit 3') is None
    assert simplecmd.cmd(command='sleep 1', timeout=0.01) is None


def test_sync_cache_and_shared_json_field():
    command = "printf '{\"counts\":{\"running\":4}}'"
    assert simplecmd.cmd(command=command, json_field='counts.running', refresh_interval=20)[0]['contents'] == '4'
    with mock.patch.object(simplecmd, '_run', side_effect=AssertionError('ran twice')):
        assert simplecmd.cmd(command=command, json_field='counts.running', refresh_interval=20)[0]['contents'] == '4'


def test_json_failure_and_nested_object():
    assert simplecmd._field('not json', 'x') is None
    assert simplecmd._field('{"x":{"y":1}}', 'x') == '{"y":1}'
    assert simplecmd._field('{"x":null}', 'x') == ''


def test_async_refresh_and_cache():
    with mock.patch.object(simplecmd, '_run', return_value='ready') as run:
        assert simplecmd.cmd(command='async-command', async_=True) is None
        for _ in range(100):
            with simplecmd._lock:
                if simplecmd._cache:
                    break
            time.sleep(.01)
        assert simplecmd.cmd(command='async-command', async_=True, refresh_interval=30)[0]['contents'] == 'ready'
        assert run.call_count == 1


def test_concurrent_requests_start_one_worker():
    gate = __import__('threading').Event()
    with mock.patch.object(simplecmd, '_run', side_effect=lambda *a: (gate.wait(.2), 'ok')[1]) as run:
        simplecmd.cmd(command='shared', async_=True)
        simplecmd.cmd(command='shared', async_=True)
        gate.set()
        for _ in range(100):
            with simplecmd._lock:
                if simplecmd._cache:
                    break
            time.sleep(.01)
        assert run.call_count == 1


def test_file_metadata_invalidates_sync_cache(tmp_path):
    watched = tmp_path / 'config'
    watched.write_text('one')
    with mock.patch.object(simplecmd, '_run', side_effect=['first', 'second']) as run:
        assert simplecmd.cmd(command='file-watch', refresh_interval=60, files=[str(watched)])[0]['contents'] == 'first'
        assert simplecmd.cmd(command='file-watch', refresh_interval=60, files=[str(watched)])[0]['contents'] == 'first'
        watched.write_text('changed and longer')
        os.utime(watched, None)
        assert simplecmd.cmd(command='file-watch', refresh_interval=60, files=[str(watched)])[0]['contents'] == 'second'
        assert run.call_count == 2


def test_environment_and_cwd_isolate_cache():
    with mock.patch.object(simplecmd, '_run', side_effect=['a', 'b', 'c']) as run:
        one = simplecmd.cmd(command='env-key', env={'TOKEN': 'a'}, refresh_interval=5)[0]['contents']
        two = simplecmd.cmd(command='env-key', env={'TOKEN': 'b'}, refresh_interval=5)[0]['contents']
        three = simplecmd.cmd(command='env-key', segment_info={'cwd': '/tmp'}, refresh_interval=5)[0]['contents']
        assert (one, two, three) == ('a', 'b', 'c')
        assert run.call_count == 3


def test_request_shell_environment_is_used():
    with mock.patch.object(simplecmd, '_run', return_value='ok') as run:
        simplecmd.cmd(command='env-check', segment_info={'env': {'REQUEST_SHELL': 'yes'}})
        assert run.call_args.args[3]['REQUEST_SHELL'] == 'yes'


def test_missing_json_field_returns_nothing():
    assert simplecmd._field(json.dumps({'x': 1}), 'missing') is None


def test_placeholder_is_shown_until_async_result_arrives():
    with mock.patch.object(simplecmd, '_run', return_value='ready'):
        assert simplecmd.cmd(command='placeholder', async_=True, refresh_interval=30,
                             placeholder='🐳 ⌛') == [
            {'contents': '🐳 ⌛', 'highlight_groups': ['window']}]
        for _ in range(100):
            with simplecmd._lock:
                if simplecmd._cache:
                    break
            time.sleep(.01)
        assert simplecmd.cmd(command='placeholder', async_=True, refresh_interval=30,
                             placeholder='loading')[0]['contents'] == 'ready'


def test_refresh_failure_preserves_last_success_within_max_age():
    with mock.patch.object(simplecmd, '_run', return_value='healthy'):
        simplecmd.cmd(command='retain', refresh_interval=1)
    key = next(iter(simplecmd._cache))
    with simplecmd._lock:
        created, value, signature = simplecmd._cache[key]
        simplecmd._cache[key] = (created - 2, value, signature)
    with mock.patch.object(simplecmd, '_run', return_value=simplecmd._FAILED):
        result = simplecmd.cmd(command='retain', async_=True, refresh_interval=1, max_age=10)
        assert result[0]['contents'] == 'healthy'
        for _ in range(100):
            with simplecmd._lock:
                if key not in simplecmd._pending:
                    break
            time.sleep(.01)
        assert simplecmd._cache[key][1] == 'healthy'


def test_successful_empty_output_is_cached_as_intentional_empty():
    with mock.patch.object(simplecmd, '_run', return_value='') as run:
        assert simplecmd.cmd(command='empty', refresh_interval=10) is None
        assert simplecmd.cmd(command='empty', refresh_interval=10) is None
        assert run.call_count == 1


def test_files_from_env_supports_multiple_kubeconfig_paths_and_fallback(tmp_path):
    first = tmp_path / 'one'
    second = tmp_path / 'two'
    fallback = tmp_path / 'fallback'
    first.write_text('a')
    second.write_text('b')
    fallback.write_text('c')
    resolved = simplecmd._resolve_files(
        [str(fallback)], 'KUBECONFIG', None,
        {'KUBECONFIG': str(first) + os.pathsep + str(second)}, str(tmp_path),
    )
    assert resolved == [str(first), str(second)]
    assert simplecmd._resolve_files(
        [str(fallback)], 'KUBECONFIG', None, {}, str(tmp_path)
    ) == [str(fallback)]
    assert simplecmd._resolve_files(
        ['relative/config'], None, None, {'HOME': str(tmp_path)}, str(tmp_path)
    ) == [str(tmp_path / 'relative' / 'config')]
    assert simplecmd._resolve_files(
        ['~/fallback'], None, None, {'HOME': str(tmp_path)}, str(tmp_path)
    ) == [str(tmp_path / 'fallback')]


def test_file_change_keeps_recent_result_while_async_refresh_runs(tmp_path):
    config = tmp_path / 'config'
    config.write_text('one')
    with mock.patch.object(simplecmd, '_run', return_value='context-a'):
        simplecmd.cmd(
            command='kube', refresh_interval=20, files_from_env='KUBECONFIG',
            files=[str(config)], async_=False,
        )
    key = next(iter(simplecmd._cache))
    config.write_text('changed')
    with mock.patch.object(simplecmd, '_run', return_value='context-b'):
        result = simplecmd.cmd(
            command='kube', refresh_interval=1, max_age=30,
            files_from_env='KUBECONFIG', files=[str(config)], async_=True,
        )
        assert result[0]['contents'] == 'context-a'
        for _ in range(100):
            with simplecmd._lock:
                if key not in simplecmd._pending:
                    break
            time.sleep(.01)
        assert simplecmd._cache[key][1] == 'context-b'
