"""Compile the patched kernel and dispatch predicate for CPU emulation."""
import argparse
from pathlib import Path
import subprocess
import tempfile


def section(path, start, end):
    content = path.read_text()
    first = content.index(start)
    return content[first:content.index(end, first)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="fixed checkout with the HIP patch applied")
    parser.add_argument("fixture", type=Path, help="verified HIP-4B-1 evox2-tg-a0.cpp")
    args = parser.parse_args()
    src = args.source.resolve()
    ggml = src / "ggml"
    cuda = ggml / "src/ggml-cuda"
    fixture = args.fixture.resolve()
    test = Path(__file__).with_name("direct-dot.cpp").resolve()

    def run(*command):
        subprocess.run(command, check=True)

    with tempfile.TemporaryDirectory(prefix="hip4c1-offline-") as temp:
        tmp = Path(temp)
        (tmp / "snippets.inc").write_text("\n".join([
            section(ggml / "src/ggml.c", "size_t ggml_nbytes(", "size_t ggml_nbytes_pad("),
            section(cuda / "common.cuh", "inline bool ggml_hip_rocmfp4_fast_device", "#endif"),
            section(cuda / "dequantize.cuh", "static __device__ __forceinline__ float rocmfp4_fast_value",
                    "static __device__ __forceinline__ float rocmfpx_fp3_value"),
            section(cuda / "ggml-cuda.cu", "static bool rocmfp4_fast_span", "static bool rocmfp4_fast_tg_try_direct_dot"),
            section(fixture, "constexpr int k =", "using clock_type"),
            section(fixture, "indices select_experts(", "bool layout("),
        ]))
        flags = ["-O2", "-g", "-fsanitize=address,undefined",
                 "-ffunction-sections", "-fdata-sections", "-ffp-contract=off",
                 "-I" + str(ggml / "include"), "-I" + str(ggml / "src"), "-I" + str(ggml / "rocmfp4")]
        run("gcc", "-std=c11", *flags, "-c", ggml / "rocmfp4/rocmfp4.c", "-o", tmp / "codec.o")
        run("g++", "-std=c++17", *flags, "-I" + temp, "-Wl,--gc-sections", "-no-pie",
            test, tmp / "codec.o", "-o", tmp / "offline-test")
        run(tmp / "offline-test")


if __name__ == "__main__":
    main()
