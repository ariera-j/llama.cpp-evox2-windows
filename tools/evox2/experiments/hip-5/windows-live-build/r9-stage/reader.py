"""PP-A0 preflight classifier over the unchanged HIP-I3 native reader."""
from contextlib import ExitStack
import hashlib
import json
import ntpath
import os
from pathlib import PureWindowsPath
import re
import subprocess
import sys
import time
import types

ENTRIES = {
    'build-final.ps1',
    'run_pp.py', 'connect.py', 'observe-pppresence.ps1', 'read-pppresence.ps1',
    'qualify_driver.py', 'qualification_worker.py', 'read-ppgpuhost.ps1',
    'read-ppeventdelta.ps1', 'monitor-llamaprocess.ps1', 'monitor-evox2ramdetail.ps1',
    'get-hipi3preaudit.ps1', 'watch-hipi3c3events.ps1', 'hip_i3_live_adapter.py',
    'hip_i3_supervisor.py', 'invoke-hipi3c3.ps1', 'probe_hip_i3_adlx.py',
    'run_hip_i3_load.py', 'hip_i3_process_audit.py', 'hip_i3_c3_fixture.py',
    'invoke-hipi3c3c0a2.ps1', 'audit_hip_i3_c3.py', 'hip_probe.py', 'get-c2a2b2gpuprobe.ps1',
}


def classify(argv):
    # Only emit matching basenames, never an unrelated command line.
    tokens = argv[1:] if argv else []
    matched = sorted({
        ntpath.basename(word).casefold()
        for token in tokens for word in re.findall(r'[^\s"\']+|"[^"]+"|\'[^\']+\'', token)
        if ntpath.basename(word.strip('"\'')).casefold() in ENTRIES
        for word in [word.strip('"\'')]
    })
    if matched:
        return matched
    if any(token.casefold() in {'-encodedcommand', '/encodedcommand', '-enc', '-ec', '-e'} for token in tokens):
        raise ValueError('opaque encoded interpreter invocation')
    return []


GATE_CLOCK = 'precise'
FIXTURE_ARGV = ['-B', '-c', 'import time; time.sleep(3)']
PHASE_PATH = PureWindowsPath(r'C:\llama-build\automation\d53r9c\phase.ps1')
READER_PATH = PHASE_PATH.with_name('reader.py')
EXPECTED_PS_FLAGS = ['-NoLogo', '-NoProfile', '-NonInteractive', '-ExecutionPolicy', 'RemoteSigned', '-File']


def transport_identity(argv, pid, filetime, parent_pid, binding):
    if binding is None or pid != parent_pid or filetime != binding['parent_filetime']:
        return False
    return (argv[1:7] == EXPECTED_PS_FLAGS and len(argv) == 9
            and PureWindowsPath(argv[7]) == PHASE_PATH and argv[8] == binding['mode'])


def interpreter_residue(argv):
    # A recognized prior transport/reader is residual even when its argv has no PP script path.
    stripped = argv[1:]
    return ('In.ReadToEnd()' in (argv[-1] if argv else '') or stripped == ['-B', '-']
            or stripped == FIXTURE_ARGV
            or any(ntpath.basename(part).casefold() == 'phase.ps1'
                   and PureWindowsPath(part).parent.name.casefold()[:5] in {'d53r5', 'd53r6', 'd53r7', 'd53r8', 'd53r9'}
                   for part in stripped))


def clocks(api):
    qpc_start = time.perf_counter_ns()
    precise_before = api.precise_clock()
    coarse = api.clock()
    precise = api.precise_clock()
    return dict(coarse=coarse, precise=precise, precise_before=precise_before,
                qpc_start_ns=qpc_start, qpc_end_ns=time.perf_counter_ns())


def check(row, name, expected, measured, ok):
    row['checks'][name] = dict(expected=expected, measured=measured, ok=bool(ok),
                               observed_qpc_ns=time.perf_counter_ns())
    if not ok:
        row['reasons'].append(name)


def scan(api, collector_pid, preflight_pid, original=None, *, gate_clock=GATE_CLOCK, binding=None):
    started = time.perf_counter_ns()
    began = clocks(api)
    before, total = api.snapshot()
    snapshot_end = clocks(api)
    rows, held = [], []
    with ExitStack() as stack:
        for pid, (parent, name) in sorted(before.items()):
            row = dict(pid=pid, ppid=parent, image=name, status='hold', checks={}, reasons=[])
            rows.append(row)
            step = 'open'
            try:
                handle = stack.enter_context(api.open(pid))
                step = 'identity'
                identity = api.ident(handle)
                actual_pid, creation = identity
                row['creation_filetime'] = creation
                row['creation_minus_begin_100ns'] = {k: creation - began[k] for k in ('coarse', 'precise')}
                check(row, 'pid_mismatch', pid, actual_pid, actual_pid == pid)
                check(row, 'invalid_creation_filetime', 'positive FILETIME', creation, creation > 0)
                bound = began[gate_clock]
                check(row, 'creation_after_snapshot_begin', bound, creation, creation <= bound)
                if gate_clock == 'coarse' and creation > began['precise']:
                    check(row, 'creation_after_precise_start', began['precise'], creation, False)
                native_pid, native_parent = api.basic(handle)
                check(row, 'native_pid_mismatch', pid, native_pid, native_pid == pid)
                check(row, 'parent_mismatch', parent, native_parent, native_parent == parent)
                alive = api.alive(handle)
                check(row, 'process_exited', True, alive, alive)
                if original is not None and pid == original[0]:
                    check(row, 'original_pid_mismatch', original[0], actual_pid, actual_pid == original[0])
                    check(row, 'original_creation_mismatch', original[1], creation, creation == original[1])
                held.append((row, handle, identity))
                if not alive:
                    continue
                step = 'image'
                image = api.image(handle)
                check(row, 'image_mismatch', name, ntpath.basename(image).casefold(),
                      ntpath.basename(image).casefold() == name)
                row['path'] = image
                step = 'command'
                argv = api.argv(api.command(handle))
                if not argv:
                    raise ValueError('interpreter command unavailable')
                if (binding is not None and pid == collector_pid and parent == preflight_pid
                    and PureWindowsPath(image) == PureWindowsPath(sys.executable)
                    and len(argv) == 4 and argv[1] == '-B'
                    and PureWindowsPath(argv[2]) == READER_PATH and argv[3] == binding['mode']):
                    kind = 'collector'
                elif (pid == preflight_pid and PureWindowsPath(image) == api.powershell
                      and transport_identity(argv, pid, creation, preflight_pid, binding)):
                    kind = 'preflight'
                elif original is not None and pid == original[0]:
                    correct = (parent == collector_pid and PureWindowsPath(image) == PureWindowsPath(sys.executable)
                               and argv[1:] == FIXTURE_ARGV)
                    check(row, 'fixture_signature_mismatch', True, correct, correct)
                    kind = 'fixture'
                else:
                    row['scripts'] = classify(argv)
                    kind = 'residual' if row['scripts'] or interpreter_residue(argv) else 'other'
                if not row['reasons']:
                    row['status'] = kind
            except (OSError, ValueError) as exc:
                row.update(step=step, code=getattr(exc, 'code', getattr(exc, 'winerror', None)),
                           error=str(exc) if isinstance(exc, ValueError) else type(exc).__name__)
                row['reasons'].append(step + '_failed')
        recheck_begin = clocks(api)
        after, after_total = api.snapshot()
        recheck_end = clocks(api)
        for row, handle, identity in held:
            pid = row['pid']
            try:
                check(row, 'snapshot_mismatch', before[pid], after.get(pid), before[pid] == after.get(pid))
                alive = api.alive(handle)
                check(row, 'process_exited_on_recheck', True, alive, alive)
                final = api.ident(handle)
                check(row, 'recheck_pid_mismatch', identity[0], final[0], identity[0] == final[0])
                check(row, 'creation_filetime_mismatch', identity[1], final[1], identity[1] == final[1])
            except (OSError, ValueError) as exc:
                row['reasons'].append('recheck_failed')
                row['recheck_error'] = getattr(exc, 'code', getattr(exc, 'winerror', None))
            if row['reasons']:
                row['status'] = 'hold'
    stamps = [began, snapshot_end, recheck_begin, recheck_end]
    precise = [item[k] for item in stamps for k in ('precise_before', 'precise')]
    coarse = [item['coarse'] for item in stamps]
    clock_order_ok = (0 < min(precise + coarse) and precise == sorted(precise) and coarse == sorted(coarse))
    return dict(total=total, recheck_total=after_total, stable=before == after,
                clock_order_ok=clock_order_ok, gate_clock=gate_clock, begin=began, snapshot_end=snapshot_end,
                recheck_begin=recheck_begin, recheck_end=recheck_end,
                scan_duration_ns=time.perf_counter_ns()-started, rows=rows,
                recheck_snapshot=[[pid, *value] for pid, value in sorted(after.items())])


def assess(result, fixture_required=False):
    statuses = [r['status'] for r in result['rows']]
    return (result['stable'] and result['clock_order_ok'] and statuses.count('collector') == 1 and statuses.count('preflight') == 1
            and statuses.count('fixture') == int(fixture_required)
            and not {'hold', 'residual'}.intersection(statuses))


def load_pinned_modules():
    repo = r'C:\llama-build\automation\llama.cpp-evox2-windows'
    main = '3a49cad66f5e74b0e0199a852da879e1cff8504e'
    subdir = 'tools/evox2/experiments/hip-i3/supervisor/hip-i3c3-b5/hip-i3c3'
    for name, digest in PINS.items():
        raw = subprocess.run(['git', '-C', repo, 'show', f'{main}:{subdir}/{name}.py'],
                             capture_output=True, check=True, timeout=4).stdout
        if hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError(f'Pinned source mismatch: {name}')
        module = types.ModuleType(name)
        module.__file__ = f'{repo}/{subdir}/{name}.py'
        sys.modules[name] = module
        exec(compile(raw, module.__file__, 'exec'), module.__dict__)



def finish_fixture(result, child, original_handle, api):
    wait_started = time.perf_counter_ns()
    try:
        try:
            result['fixture_exit'] = child.wait(timeout=5)
        except subprocess.TimeoutExpired:
            result['fixture_timed_out'] = True
            child.kill()
            child.wait(timeout=2)
            raise
        handle = int(original_handle)
        result['fixture_original_exit'] = dict(identity=api.ident(handle), alive=api.alive(handle),
                                               observed_qpc_ns=time.perf_counter_ns())
    finally:
        result['fixture_wait_ns'] = time.perf_counter_ns() - wait_started
        original_handle.Close()
        result['fixture_original_closed'] = True


def main():
    began = time.perf_counter_ns()
    result = dict(source='HIP-I3 Native reader / PP-A0 identity', gate_clock=GATE_CLOCK, status='hold')
    try:
        load_pinned_modules()
        from hip_i3_process_audit import Native
        from hip_i3_events import filetime_value, native
        import ctypes as ct
        from ctypes import wintypes as w

        class MeasuredNative(Native):
            def __init__(self):
                super().__init__()
                native(self.kernel, 'GetSystemTimePreciseAsFileTime', None, ct.POINTER(w.FILETIME))

            def precise_clock(self):
                value = w.FILETIME()
                self.kernel.GetSystemTimePreciseAsFileTime(ct.byref(value))
                return filetime_value(value)

        api = MeasuredNative()
        pid, parent = os.getpid(), os.getppid()
        mode, = sys.argv[1:]
        if mode not in ('Recovery', 'Contrast', 'Preflight'):
            raise ValueError('unexpected phase')
        binding = dict(parent_filetime=int(os.environ['PP_R5_PARENT_FILETIME']), mode=mode)
        result['baseline'] = scan(api, pid, parent, binding=binding)
        if assess(result['baseline']) and mode != 'Contrast':
            result['status'] = 'ok'
        elif assess(result['baseline']):
            result['fixture_launch_begin'] = clocks(api)
            child = subprocess.Popen([sys.executable, *FIXTURE_ARGV])
            result['fixture_popen_return'] = clocks(api)
            original_handle = child._handle
            handle = int(original_handle)
            try:
                ident = tuple(api.ident(handle))
                native_identity = tuple(api.basic(handle))
                image = api.image(handle)
                args_match = api.argv(api.command(handle))[1:] == FIXTURE_ARGV
                alive = api.alive(handle)
                original_ok = (ident[0] == child.pid and ident[1] > 0 and native_identity == (child.pid, pid)
                               and PureWindowsPath(image) == PureWindowsPath(sys.executable)
                               and args_match and alive)
                result['fixture_original'] = dict(expected_pid=child.pid, expected_parent=pid, identity=ident,
                    native_identity=native_identity, image=image, args_match=args_match, alive=alive,
                    ok=original_ok, observed_qpc_ns=time.perf_counter_ns())
                if original_ok:
                    result['contrast'] = scan(api, pid, parent, ident, binding=binding)
            finally:
                finish_fixture(result, child, original_handle, api)
            result['post'] = scan(api, pid, parent, binding=binding)
            child_absent = all(row['pid'] != child.pid for row in result['post']['rows'])
            result['fixture_absent_post'] = child_absent
            if (result.get('fixture_original', {}).get('ok') and result.get('contrast')
                    and assess(result['contrast'], True) and result['fixture_exit'] == 0 and child_absent
                    and tuple(result['fixture_original_exit']['identity']) == ident
                    and not result['fixture_original_exit']['alive'] and assess(result['post'])):
                result['status'] = 'ok'
    except (ValueError, OSError, subprocess.SubprocessError) as exc:
        result['error'] = type(exc).__name__
    result['elapsed_ms'] = (time.perf_counter_ns() - began) // 1_000_000
    print(json.dumps(result, ensure_ascii=True))
    return 0 if result['status'] == 'ok' else 23


PINS = {'hip_i3_contract': '7537e506402025959c769ba5c1977bb1d0a610990f33a71b242374cf5246a55f', 'hip_i3_c3_contract': '0e828dd1dc97e7d19aab506f6d2a41a17f7c449a87fb4c61c787e54c7f021aad', 'hip_i3_events': '30286781dc7f4a53d56f1a09900ea2384c479c3339abb7aac3eea062965d67a7', 'hip_i3_process_audit': '740682b3e4e08d75d5325f6f6f740f050727d28071edf6887012820032a9333e'}

if __name__ == "__main__":
    raise SystemExit(main())
