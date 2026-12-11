"""Create a new PP-A0 fixture from the HIP-5C-1 formal fixture and R1 evidence."""

import hashlib
import importlib.util
import json
import shutil
import sys
from pathlib import Path, PureWindowsPath

old, work, io_script = map(Path, sys.argv[1:4])
index, system, application = map(int, sys.argv[4:7])
remote_root = PureWindowsPath(r"C:\llama-build\automation\d53pmf2")
old_stage = PureWindowsPath(r"C:\llama-build\automation\d53r11d2r2fr1\candidate-source")
stage = remote_root / "candidate-source"
run_id = f"hip-5c-2b-r4-balanced512-fixed-{index}"
fixture_name = f"pp{index}-s{system}-a{application}"
root = remote_root / fixture_name
local = work / fixture_name


def file_hash(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write(path, value):
    path.write_bytes(json.dumps(value, separators=(",", ":")).encode("utf-8") + b"\n")


config_path, capsule_path = old / "config.json", old / "capsule.json"
assert file_hash(config_path) == "99879377289d20476be1d26150d5cd9fbda30fac4c64bd7cc0dfe0b257e732ef"
assert file_hash(capsule_path) == "5d3b5eff628046bf739187bcc9a363d1e3d6b931a6b69bd36cafc74f3eb83a72"
config, capsule = [json.loads(path.read_bytes()) for path in (config_path, capsule_path)]
cpu_plan = json.loads((work / "windows-cpu-plan.json").read_bytes())
old_case = capsule["plan"]["plan"]["config"]
assert cpu_plan["plan"]["config"] == {**old_case, "warmup": 5, "samples": 20}
assert cpu_plan["plan"]["op_count"] == 26
assert file_hash(io_script) == "1343a71c97c0997ca3615c1a0d5e3fc58284852d02848a08d4063e4eee0eb565"
spec = importlib.util.spec_from_file_location("pp_a0_io", io_script)
pp = importlib.util.module_from_spec(spec)
spec.loader.exec_module(pp)
pp.validate_plan(cpu_plan)

b3_file = work / "b3-accepted.json"
b3 = json.loads(b3_file.read_bytes())
after = json.loads((work / "b3-after.json").read_bytes())
assert b3["state"] == "pass" and b3["gpu_launches"] == 3 and len(b3["recovery"]) == 3
assert b3["host_shutdown_audit_ok"] and b3["pmode_shutdown_audit_ok"]
assert after["boot"] == 74315 and after["boot_filetime"] == "134414579665000000"
assert b3["host_shutdown_audit"]["boot"] == {"record": after["boot"], "filetime": after["boot_filetime"]}
adapter = b3["wddm_address"]["luid"].lower()
hip = b3["raw"]["hip"]
assert hip["gcn_arch_name"] == "gfx1151" and hip["pci_bus_id_norm"] == "0000:c5:00.0"
binding = {**capsule["binding"], "boot": after["boot_filetime"], "adapter": adapter}
hardware = {**config["hardware"], "luid": [int(part, 16) for part in adapter.split("_")[1:]]}
qualification = json.loads((old / "boot-qualification.json").read_bytes())
qualification.update(binding=binding, hardware=hardware, boot_record=after["boot"],
                     b3_evidence_sha256=file_hash(b3_file),
                     wddm_physical_adapters=b3["wddm_physical"]["physical_adapter_count"])

local.mkdir()
boot_file = local / "boot-qualification.json"
write(boot_file, qualification)
executable = PureWindowsPath(capsule["executable"])
argv = [str(executable), "run", *pp.config_args(cpu_plan["plan"]["config"]), run_id, str(index),
        str(executable.parent / "ggml-hip.dll"), str(root / run_id / "worker" / run_id)]
capsule.update(run_id=run_id, process_index=index, plan=cpu_plan, argv=argv, binding=binding,
               event_cursors={"System": system, "Application": application})
capsule_file = local / "capsule.json"
write(capsule_file, capsule)

for pin in config["source_pins"]:
    path = PureWindowsPath(pin["path"])
    if path.is_relative_to(old_stage):
        pin["path"] = str(stage / path.relative_to(old_stage))
        expected = {
            "connect.py": "7143dc7af6d76cb78226f24b048c2a45b1405d05689664756ce68ce2c1e3b875",
            "PModeTaskObservation.ps1": "8b21eb37e8483447f7c6ef3a3d51b1fd6cc4b7c8878c15af505be02d7da92b32",
        }.get(path.name)
        if expected is not None:
            candidate = work / "patched" / path.name
            assert file_hash(candidate) == expected
            pin.update(sha256=expected, bytes=candidate.stat().st_size)
config.update(capsule_sha256=file_hash(capsule_file), hardware=hardware, standard=str(stage / "standard"),
              boot_qualification={"path": str(root / boot_file.name), "bytes": boot_file.stat().st_size,
                                  "sha256": file_hash(boot_file)})
write(local / "config.json", config)
for name, expected in (
    ("Invoke-R2BSmall.ps1", "9c051bea8a0d7b79281b2cb088191f48fb449d4798f92a04d6651e961fbd3ec5"),
    ("Check-R2BSmallConfig.py", "9510653ef1ff7867c8a7bf516d45a504e6ae0f858ec8a80765e37fa1ebe0c977"),
):
    assert file_hash(old / name) == expected
    shutil.copyfile(old / name, local / name)
print(json.dumps({"fixture": fixture_name, "run_id": run_id,
                  "sha256": {file.name: file_hash(file) for file in local.iterdir()}}, indent=2))
