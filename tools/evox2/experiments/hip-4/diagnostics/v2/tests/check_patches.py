"""Verify the full/incremental patch equivalence and the disabled compile path."""
import argparse
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory

REVIEW = Path(__file__).resolve().parents[1]
BASE = [
    Path("ggml/src/ggml-cuda/common.cuh"),
    Path("ggml/src/ggml-cuda/ggml-cuda.cu"),
    Path("ggml/src/ggml-hip/CMakeLists.txt"),
]
HEADER = Path("ggml/src/ggml-cuda/fast-tg-profile.hpp")
GUARD = b"#if defined(GGML_USE_HIP) && defined(_WIN32) && defined(GGML_HIP_FAST_TG_PROFILE)"


def apply(dest, patch):
    cmd = ["git", "apply", "--whitespace=error-all"]
    subprocess.run([*cmd, "--check", str(patch)], cwd=dest, check=True)
    subprocess.run([*cmd, str(patch)], cwd=dest, check=True)
    subprocess.run([*cmd, "--reverse", "--check", str(patch)], cwd=dest, check=True)


def compile_off(data):
    lines = []
    depth = 0
    for line in data.splitlines(keepends=True):
        directive = line.lstrip()
        if depth > 0:
            if re.match(rb"#\s*if", directive):
                depth += 1
            elif re.match(rb"#\s*endif\b", directive):
                depth -= 1
            elif depth == 1 and re.match(rb"#\s*(else|elif)\b", directive):
                raise AssertionError("diagnostic guard has a live OFF branch")
        elif directive.rstrip() == GUARD:
            depth = 1
        else:
            lines.append(line)
    assert depth == 0
    return b"".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("repo", type=Path, help="Git directory with the fixed experiment commit and blobs")
    parser.add_argument("old_patch", type=Path)
    args = parser.parse_args()
    base = "ce6ce3646d7da98b028447b8f42697c78f26f897"
    old_patch = args.old_patch.resolve()
    with TemporaryDirectory() as folder:
        root = Path(folder)
        clean = root / "clean"
        for path in BASE:
            dest = clean / path
            dest.parent.mkdir(parents=True, exist_ok=True)
            dest.write_bytes(subprocess.check_output(
                ["git", f"--git-dir={args.repo.resolve()}", "show", f"{base}:{path.as_posix()}"]))
        full, incremental = root / "full", root / "incremental"
        shutil.copytree(clean, full)
        shutil.copytree(clean, incremental)
        apply(full, REVIEW / "hip-fast-tg-profile.patch")
        apply(incremental, old_patch)
        apply(incremental, REVIEW / "HIP-4B-4B-to-4C-code.diff")
        for path in (*BASE, HEADER):
            assert (full / path).read_bytes() == (incremental / path).read_bytes(), path
        for path in BASE[:2]:
            assert compile_off((full / path).read_bytes()) == (clean / path).read_bytes(), path
        cmake = (full / BASE[2]).read_bytes()
        assert re.search(rb'option\(GGML_HIP_FAST_TG_PROFILE "[^"]+" OFF\)\nif \(WIN32 AND GGML_HIP_FAST_TG_PROFILE\)\n'
                         rb'    target_compile_definitions\(ggml-hip PRIVATE GGML_HIP_FAST_TG_PROFILE\)\nendif\(\)', cmake)
        cuda = (full / BASE[1]).read_bytes()
        assert b'if (profile_env && std::strcmp(profile_env, "1") == 0)' in cuda
        assert (full / BASE[1]).read_bytes().count(b'TG4A,v2,error') == 2
    print("PASS fixed base application/reverse checks, full/incremental equivalence, compile-time OFF byte equality, default runtime OFF gate")


if __name__ == "__main__":
    main()
