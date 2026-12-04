"""Offline mocks for the B-2 collector, fail-closed replay and C0-A-2 controls."""
from contextlib import contextmanager
import ctypes as ct
import json
from pathlib import Path, PureWindowsPath
import tempfile
import unittest
from unittest.mock import Mock

from audit_hip_i3_c3 import replay
from hip_i3_c3_contract import ADLX, CAPSULE_SCHEMA, COMMON_RAW, HERE, STAGING, WINDOWS_AUDIT_FILES, capsule
from hip_i3_c3_windows import compare_snapshots, validate_snapshot
from hip_i3_contract import raw_manifest
from hip_i3_process_audit import (AUDITOR, C0, COLLECTOR, Native, NativeFault, ProcessBasic, ProcessEntry,
                                  TokenUser, U32, UnicodeString, census_entry, collect, decode_command, interpreter,
                                  token_sid, validate_census, walked)
from test_hip_i3_c3 import ID, approval
from test_hip_i3_c3_b1 import AUDIT, OWNER, WRAPPER, checked_snapshot, snapshot, synthetic_windows_mock

ROOT = PureWindowsPath(r"C:\llama-build\automation\hip-i3c3")
UNRELATED = 978
PAST = 979
COLLECTOR_PID = 1100


class MockApi:
    def __init__(self):
        self.skeleton = {WRAPPER[0]: (12, "powershell.exe"), OWNER[0]: (WRAPPER[0], "python.exe"),
                         AUDIT["pre"][0]: (OWNER[0], "powershell.exe"),
                         COLLECTOR_PID: (AUDIT["pre"][0], "python.exe"),
                         UNRELATED: (10, "python3.14t.exe")}
        self.created = dict((pid, ident) for pid, ident in (WRAPPER, OWNER, AUDIT["pre"]))
        self.created |= {UNRELATED: OWNER[1] - 2, COLLECTOR_PID: OWNER[1] + 2}
        self.commands = {
            WRAPPER[0]: ["powershell.exe", "-NoProfile", "-File", str(ROOT / "Invoke-HipI3C3.ps1"), "-RunId", ID],
            OWNER[0]: ["python.exe", "-I", "-B", str(ROOT / "hip_i3_supervisor.py"), "--run-id", ID],
            AUDIT["pre"][0]: ["powershell.exe", "-NonInteractive", "-ExecutionPolicy", "RemoteSigned", "-File",
                              str(ROOT / AUDITOR), "-SupervisorId", str(OWNER[0]), "-AuditRole", "pre", "-RunId", ID],
            COLLECTOR_PID: ["python.exe", "-I", "-B", str(ROOT / COLLECTOR), "--role", "pre", "--run-id", ID,
                            "--audit-pid", str(AUDIT["pre"][0])],
            UNRELATED: ["python3.14t.exe", r"C:\normal\app.py", "EXAMPLE_PRIVATE_ARGUMENT"],
        }
        self.clock = Mock(side_effect=[OWNER[1] + 10, OWNER[1] + 12])
        self.closed = []
        self.snapshots = []
        self.owner_values = {}
        self.open_errors = {}
        self.command_errors = {}
        self.parents = {}

    def snapshot(self):
        view = self.snapshots.pop(0) if self.snapshots else self.skeleton
        if isinstance(view, Exception):
            raise view
        return dict(view), 174

    @contextmanager
    def open(self, pid):
        if pid in self.open_errors:
            raise NativeFault(self.open_errors[pid])
        try:
            yield pid
        finally:
            self.closed.append(pid)

    def owner(self, handle):
        return self.owner_values.get(handle, b"own")

    def ident(self, handle):
        return [handle, self.created[handle]]

    def alive(self, handle):
        return True

    def image(self, handle):
        return "C:\\verified\\" + self.skeleton[handle][1]

    def basic(self, handle):
        return (handle, self.parents.get(handle, self.skeleton[handle][0]))

    def command(self, handle):
        if handle in self.command_errors:
            raise NativeFault(self.command_errors[handle])
        return self.commands[handle]

    def argv(self, value):
        return value

    def pinned_image(self, image, name):
        return True

    def collect(self):
        return collect(self, ID, "pre", AUDIT["pre"][0], self.ident(COLLECTOR_PID), ROOT)


def verify(data):
    return validate_census(data, ID, "pre", AUDIT["pre"], owner=OWNER, wrapper=WRAPPER)


def row_at(census, pid):
    return next(row for row in census["rows"] if row["pid"] == pid)


class CollectorTests(unittest.TestCase):
    def test_current_and_unrelated_owner_evidence(self):
        api = MockApi()
        data = api.collect()
        self.assertEqual(verify(data)[0], COLLECTOR_PID)
        self.assertEqual(row_at(data, UNRELATED)["selector"], {"kind": "other"})
        self.assertEqual(row_at(data, UNRELATED)["owner"], "same")
        self.assertNotIn("EXAMPLE_PRIVATE_ARGUMENT", json.dumps(data))
        self.assertEqual(sorted(api.closed), sorted([*api.skeleton, COLLECTOR_PID]))
        other_user = MockApi()
        other_user.owner_values[UNRELATED] = b"foreign"
        data = other_user.collect()
        self.assertEqual(row_at(data, UNRELATED)["owner"], "different")
        verify(data)

    def test_open_error_5_is_unknown_and_unreadable_same_user_holds(self):
        for error_at in ("open", "command"):
            with self.subTest(error_at=error_at):
                api = MockApi()
                getattr(api, f"{error_at}_errors")[UNRELATED] = 5 if error_at == "open" else 0xC0000022
                data = api.collect()
                failed = row_at(data, UNRELATED)
                self.assertEqual(failed["owner"], "unknown" if error_at == "open" else "same")
                self.assertEqual(failed["failure"][0], error_at)
                with self.assertRaisesRegex(ValueError, "UNKNOWN / HOLD"):
                    verify(data)
        api = MockApi()
        api.owner_values[UNRELATED] = b"foreign"
        api.command_errors[UNRELATED] = 0xC0000022
        with self.assertRaisesRegex(ValueError, "UNKNOWN / HOLD"):
            verify(api.collect())

    def test_past_c3_other_directory_and_other_run(self):
        api = MockApi()
        api.skeleton[PAST] = (2, "python.exe")
        api.created[PAST] = OWNER[1] - 15
        api.commands[PAST] = ["python.exe", str(ROOT.with_name("hip-i3c3-old") / "hip_i3_c3_fixture.py"),
                              "--run-id", "b" * 32]
        data = api.collect()
        self.assertFalse(row_at(data, PAST)["selector"]["fixed"])
        with self.assertRaisesRegex(ValueError, "RESIDUAL / HOLD"):
            verify(data)

    def test_pid_reuse_before_open_and_parent_mismatch(self):
        for mode in ("reuse", "parent"):
            with self.subTest(mode=mode):
                api = MockApi()
                if mode == "reuse":
                    api.created[UNRELATED] = OWNER[1] + 11
                else:
                    api.parents[UNRELATED] = 99
                data = api.collect()
                self.assertEqual(row_at(data, UNRELATED)["failure"][0], "identity" if mode == "reuse" else "basic")
                with self.assertRaisesRegex(ValueError, "UNKNOWN / HOLD"):
                    verify(data)

    def test_new_or_exited_interpreter_in_second_snapshot(self):
        for mode in ("created", "exited"):
            with self.subTest(mode=mode):
                api = MockApi()
                second = dict(api.skeleton)
                if mode == "created":
                    second[PAST] = (2, "pwsh.exe")
                else:
                    del second[UNRELATED]
                api.snapshots = [api.skeleton, second]
                with self.assertRaisesRegex(ValueError, "UNKNOWN / HOLD"):
                    verify(api.collect())

    def test_second_enumeration_failure_closes_all_handles(self):
        api = MockApi()
        api.snapshots = [api.skeleton, NativeFault(5)]
        with self.assertRaises(NativeFault):
            api.collect()
        self.assertEqual(sorted(api.closed), sorted([*api.skeleton, COLLECTOR_PID]))

    def test_c0_has_only_approved_parent_and_its_collector(self):
        api = MockApi()
        auditor = AUDIT["pre"]
        api.skeleton = {auditor[0]: (12, "powershell.exe"), COLLECTOR_PID: (auditor[0], "python.exe")}
        api.commands[auditor[0]] = ["powershell.exe", "-File", str(ROOT / C0), "-RunId", ID]
        api.commands[COLLECTOR_PID][api.commands[COLLECTOR_PID].index("pre")] = "c0"
        data = collect(api, ID, "c0", auditor[0], api.ident(COLLECTOR_PID), ROOT)
        validate_census(data, ID, "c0", auditor)
        with self.assertRaises(ValueError):
            validate_census(data, ID, "c0", [auditor[0], auditor[1] - 1])

    def test_ambiguous_launch_and_unsupported_option_fail_closed(self):
        for name in ("python.exe", "pythonw.exe", "python3.exe", "python3.14t.exe", "python_d.exe",
                     "py.exe", "pythonw_d.exe", "pwsh.exe", "powershell.exe", "powershell_ise.exe"):
            self.assertTrue(interpreter(name), name)
        for argv, exe in ((["python.exe", "-m", "package"], "python.exe"),
                          (["python.exe", "-c", "SENSITIVE"], "python.exe"),
                          (["python.exe", "relative.py"], "python.exe"),
                          (["powershell.exe", "-EncodedCommand", "SENSITIVE"], "powershell.exe"),
                          (["pwsh.exe"], "pwsh.exe")):
            self.assertEqual(census_entry(argv, exe, ROOT, 12, True), {"kind": "opaque"})

    def test_event_worker_must_be_exact_held_post_identity(self):
        worker = AUDIT["events"][:]
        worker[1] = OWNER[1]
        from test_hip_i3_c3 import native_census
        data = snapshot("post")
        data["C3Audit"] = native_census("post", WRAPPER, OWNER, AUDIT["post"], worker)
        validate_snapshot(data, ID, "post", OWNER, AUDIT["post"], worker, wrapper=WRAPPER)
        for change in ("pid", "parent", "binding", "image"):
            row = row_at(data["C3Audit"], worker[0])
            old = dict(row)
            if change == "pid":
                row["creation"] += 1
            elif change == "parent":
                row["parent"] -= 1
                next(item for item in data["C3Audit"]["recheck"] if item[0] == worker[0])[1] = row["parent"]
            else:
                row["selector"] = row["selector"] | {"bound" if change == "binding" else "fixed": False}
            with self.subTest(change=change), self.assertRaises(ValueError):
                validate_snapshot(data, ID, "post", OWNER, AUDIT["post"], worker, wrapper=WRAPPER)
            row.update(old)
            data["C3Audit"]["recheck"] = [[r["pid"], r["parent"], r["image"]] for r in data["C3Audit"]["rows"]]


class AbiTests(unittest.TestCase):
    def test_layouts_and_enum_termination(self):
        if ct.sizeof(ct.c_void_p) == 8:
            self.assertEqual((ct.sizeof(ProcessEntry), ct.sizeof(ProcessBasic), ct.sizeof(UnicodeString),
                              ct.sizeof(TokenUser)), (568, 48, 16, 16))
        self.assertEqual(list(walked(lambda _: True, lambda _: False, 1, lambda: 18)), [1])
        for first, code in ((True, 5), (False, 18)):
            with self.assertRaises(NativeFault) as exc:
                list(walked(lambda _: first, lambda _: False, 1, lambda: code))
            self.assertEqual(exc.exception.code, code)

    def test_command_buffer_boundaries_and_utf16(self):
        header = ct.sizeof(UnicodeString)
        buffer = ct.create_string_buffer(header + 12)
        value = UnicodeString.from_buffer(buffer)
        initial = ct.addressof(buffer) + header
        value.length, value.maximum, value.pointer = 4, 6, initial
        ct.memmove(initial, b"O\0K\0\0\0", 6)
        self.assertEqual(decode_command(buffer, header + 6), "OK")
        for length, maximum, pointer, used in ((4, 6, initial - 2, len(buffer)), (4, 6, initial, header + 4),
                                               (3, 6, initial, len(buffer)), (4, 5, initial, len(buffer)),
                                               (6, 6, initial, len(buffer)), (0, 6, initial, len(buffer)),
                                               (8, 6, initial, len(buffer)), (4, 6, initial + 1, len(buffer)),
                                               (4, 6, None, len(buffer)), (4, 6, initial, len(buffer) + 1)):
            with self.subTest(length=length, maximum=maximum, pointer=pointer, used=used):
                value.length, value.maximum, value.pointer = length, maximum, pointer
                with self.assertRaises(NativeFault):
                    decode_command(buffer, used)
        value.length, value.maximum, value.pointer = 4, 6, initial
        ct.memmove(initial, b"\x00\xd8K\0\0\0", 6)
        with self.assertRaises(NativeFault):
            decode_command(buffer, len(buffer))

    def test_token_sid_pointer_and_declared_length(self):
        header = ct.sizeof(TokenUser)
        buffer = ct.create_string_buffer(header + 12)
        value = TokenUser.from_buffer(buffer)
        value.sid = ct.addressof(buffer) + header
        sid = b"\x01\x01\x00\x00\x00\x00\x00\x05\x12\x00\x00\x00"
        ct.memmove(value.sid, sid, len(sid))
        self.assertEqual(token_sid(buffer, len(buffer)), sid)
        with self.assertRaises(NativeFault):
            token_sid(buffer, len(buffer) - 1)
        value.sid = ct.addressof(buffer)
        with self.assertRaises(NativeFault):
            token_sid(buffer, len(buffer))

    def test_ntstatus_and_return_size_errors(self):
        api = Native.__new__(Native)
        api.ntdll = Mock()
        query = api.ntdll.NtQueryInformationProcess
        for fn in (api.basic, api.command):
            query.return_value = -1073741790
            with self.assertRaises(NativeFault) as exc:
                fn(7)
            self.assertEqual(exc.exception.code, 0xC0000022)
        query.return_value = 0
        with self.assertRaises(NativeFault):
            api.basic(7)
        with self.assertRaises(NativeFault):
            api.command(7)

        def fake_query(_, cls, target, size, length):
            self.assertEqual(cls, 60)
            used = ct.cast(length, ct.POINTER(U32))
            if target is None:
                used[0] = 256
                return -1073741820  # STATUS_INFO_LENGTH_MISMATCH
            used[0] = size + 1
            return 0

        query.side_effect = fake_query
        with self.assertRaises(NativeFault):
            api.command(7)


class ReplayTests(unittest.TestCase):
    def test_pre_post_roles_and_collector_freshness(self):
        pre, post = checked_snapshot("pre"), checked_snapshot("post")
        compare_snapshots(pre, post)
        for change in ({"collector": pre["collector"]}, {"audit": pre["audit"]}, {"census_ended": pre["census_ended"]}):
            with self.assertRaisesRegex(ValueError, "stale or reused"):
                compare_snapshots(pre, post | change)

    def test_independent_replay_rejects_bad_inventory_and_mixed_version(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            approved, digest, _ = synthetic_windows_mock(root)
            required = COMMON_RAW | WINDOWS_AUDIT_FILES
            for variant in ("row-removed", "partial", "invented-owner", "omitted", "version", "raw-changed"):
                row = snapshot("post")
                census = row["C3Audit"]
                before = raw_manifest(root, required)
                if variant == "row-removed":
                    census["rows"].pop()
                if variant == "partial":
                    census["terminal"][1] = 5
                if variant == "invented-owner":
                    target = census["rows"][0]
                    target.update(owner="different", creation=None, failure=["open", 5], selector=None)
                if variant == "omitted":
                    del row["C3Audit"]
                if variant == "version":
                    census["version"] += 1
                if variant == "raw-changed":
                    row["changed"] = True
                (root / "post.stdout.log").write_text(json.dumps(row), encoding="utf-8")
                manifest = before if variant == "raw-changed" else raw_manifest(root, required)
                result = replay(root, approved, digest, manifest)
                with self.subTest(variant=variant):
                    self.assertEqual(result["status"], "FAIL", result)

    def test_failed_run_reports_unknown_and_missing_raw_without_accepting(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            approved, digest, _ = synthetic_windows_mock(root)
            life = root / "lifecycle.json"
            lifecycle = json.loads(life.read_bytes())
            lifecycle["candidate_complete"] = False
            life.write_text(json.dumps(lifecycle), encoding="utf-8")
            pre = snapshot("pre")
            row = pre["C3Audit"]["rows"][-1]
            row.update(owner="unknown", creation=None, failure=["open", 5], selector=None)
            (root / "pre.stdout.log").write_text(json.dumps(pre), encoding="utf-8")
            (root / "post.stdout.log").write_bytes(b"")
            result = replay(root, approved, digest, raw_manifest(root, COMMON_RAW | WINDOWS_AUDIT_FILES))
            self.assertEqual(result["status"], "FAIL")
            self.assertEqual(result["process_audit"]["pre"]["state"], "UNKNOWN")
            self.assertEqual(result["process_audit"]["post"]["state"], "MISSING")

    def test_schema_and_pin_mismatch(self):
        self.assertEqual(CAPSULE_SCHEMA, 5)
        data = approval(offline=False)
        data["pins"].pop(str(STAGING / COLLECTOR))
        with self.assertRaisesRegex(ValueError, "pin inventory"):
            capsule(data, data["profile"], ID)
        live = approval("live-host-only", offline=False)
        live["pins"][str(ADLX)] = "1" * 64
        with self.assertRaisesRegex(ValueError, "ADLX pin"):
            capsule(live, live["profile"], ID)

    def test_powershell_source_keeps_fixed_modules_and_read_only_entry(self):
        script = (HERE / "Invoke-HipI3C3C0A2.ps1").read_text("utf-8-sig")
        self.assertIn("[AllowEmptyCollection()][string[]]$Arguments", script)
        self.assertIn("if ($last.ExitCode -ne 0)", script)
        self.assertIn("Invoke-Evox2NativeCapture", script)
        self.assertIn("refs/remotes/origin/main", script)
        self.assertIn("ReparsePoint", script)
        self.assertIn("Get-C0AclDigest", script)
        self.assertIn("if ($stopReasons.Count) { exit 1 }", script)
        self.assertNotRegex(script, r"(?i)\b(?:fetch|checkout|reset|merge|Set-Acl|New-Item)\b")
        audit = (HERE / "Get-HipI3PreAudit.ps1").read_text("utf-8-sig")
        self.assertNotIn("Win32_Process", audit)
        self.assertIn("Join-Path $PSScriptRoot 'standard'", audit)


if __name__ == "__main__":
    unittest.main()
