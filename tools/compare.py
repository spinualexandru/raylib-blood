#!/usr/bin/env python3
"""Compare the port against the selected C checkout in an isolated Blood package."""
from pathlib import Path
import argparse
import os
import re
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tools/compare"
SEEDS = 96


def fields(t):
    if t in ("float", "int"):
        return [""]
    if t == "Matrix":
        # C declares rows in the order m0, m4, m8, m12, m1, ...
        return [f".m{col*4 + row}" for row in range(4) for col in range(4)]
    if t in ("float3", "float16"):
        return [f".v[{i}]" for i in range(int(t[5:]))]
    size = 4 if t == "Quaternion" else int(t[-1])
    return ["." + component for component in "xyzw"[:size]]


def construct(t, offset):
    if t == "float":
        return f"data.v[{offset}]"
    if t == "Quaternion":
        t = "Vector4"
    items = [f"{key[1:]}: data.v[{offset+i}]" for i, key in enumerate(fields(t))]
    return t + " { " + ", ".join(items) + " }"


def raymath(source, work):
    # Share the input bytes, then compare individual components, including
    # pointer outputs such as Vector3OrthoNormalize's pair of vectors.
    c = ['''#define RAYMATH_STATIC_INLINE
#include "raymath.h"
#include <string.h>
void ref_math(int kind, int seed, float *input, float *output) {
    unsigned int state = seed + kind * 127 + 15773;
    for (int i = 0; i < 48; ++i) {
        state = state*1664525u + 1013904223u;
        input[i] = ((int)(state >> 16) - 32768) / 8192.0f;
    }
    switch (kind) {''']
    blood = ['''namespace raylib

@repr(C) @derive(Copy)
priv struct Values { v: [f32; 48] }

priv extern service MathReference {
    fn run(kind: i32, seed: i32, mut input: Values, mut output: Values) = "ref_math"
}

priv fn near_component(a: f32, b: f32) -> bool {
    if a == b || (a.is_nan() && b.is_nan()) { return true }
    if !a.is_finite() || !b.is_finite() { return false }
    std.f32.abs(a - b) <= 0.00001*std.f32.max(1.0, std.f32.abs(b))
}
''']
    api = (ROOT / "api.tsv").read_text().splitlines()[1:]
    names = {cols[1]: cols[2] for cols in (line.split("\t") for line in api) if cols[0] == "raymath.h"}
    matches = re.findall(r"^RMAPI (\w+) (\w+)\((.+?)\)", (source / "raymath.h").read_text(), re.M)
    assert len(matches) == len(names) == 146
    for index, (ret, name, args) in enumerate(matches):
        c.append(f"    case {index}: {{")
        blood.extend([f'test "reference parity for {name}" {{', '    provide { MathReference } {',
                      '        let data = Values { v: [0.0; 48] }', '        let expected = data',
                      f'        for seed in 0..{SEEDS} {{',
                      f'            MathReference.run({index}, seed.to_i32(), mut data, mut expected)'])
        c_args, blood_args, outputs = [], [], []
        offset = 0
        for i, param in enumerate(args.split(", ") if args != "void" else []):
            t = param.removeprefix("const ").split()[0]
            key = f"v{i}"
            pointer = "*" in param
            c.append(f"        {t} {key}; memcpy(&{key}, input + {offset}, sizeof {key});")
            blood.append(f"            let {key} = {construct(t, offset)}")
            c_args.append(("&" if pointer else "") + key)
            blood_args.append(("mut " if pointer else "") + key)
            if pointer:
                outputs.append((t, key))
            offset += len(fields(t))
        assert offset <= 48
        c_call = f"{name}({', '.join(c_args)})"
        blood_call = f"{names[name]}({', '.join(blood_args)})"
        if ret != "void":
            c_call = f"{ret} result = {c_call}"
            blood_call = "let result = " + blood_call
            outputs.append((ret, "result"))
        c.append(f"        {c_call};")
        blood.append("            " + blood_call)
        offset = 0
        for t, key in outputs:
            if t == "int":
                c.append(f"        output[{offset}] = (float){key};")
                blood.append(f"            assert {key} == (expected.v[{offset}] != 0.0)")
            else:
                c.append(f"        memcpy(output + {offset}, &{key}, sizeof {key});")
                for i, field in enumerate(fields(t)):
                    blood.append(f"            assert near_component({key}{field}, expected.v[{offset+i}])")
            offset += len(fields(t))
        assert 0 < offset <= 48
        c.append("        break;\n    }")
        blood.append("        }\n    }\n}\n")
    c.append("    }\n}")
    (work / "reference.c").write_text("\n".join(c))
    (work / "src/reference_tests.blood").write_text("\n".join(blood))
    print(f"Comparing {len(matches)*SEEDS} math cases and 571 images against C", flush=True)


def compare(source):
    with tempfile.TemporaryDirectory(dir=ROOT / "build") as directory:
        work = Path(directory)
        shutil.copytree(ROOT / "src", work / "src", ignore=shutil.ignore_patterns("*_tests.blood"))
        for name in ("images", "audio"):
            shutil.copy(FIXTURES / f"{name}.blood.in", work / f"src/reference_{name}_tests.blood")
        (work / "build").mkdir()
        lib = "build/libraylib_backend.a"
        shutil.copy(ROOT / lib, work / lib)
        manifest = (ROOT / "package.blood").read_text()
        symbols = ", ".join(f'"{name}"' for name in (
            "ref_math", "ref_filter", "ref_case", "ref_storage_hooks", "ref_read_bytes",
            "ref_read_text", "ref_write_bytes", "ref_write_text", "ref_trace", "ref_trace_received",
            "ref_emit_trace", "ref_fill", "ref_process", "ref_mix", "ref_audio_seen", "ref_audio_mask",
        ))
        (work / "package.blood").write_text(manifest.replace("symbols: [", f"symbols: [\n            {symbols}"))
        raymath(source, work)
        # Blood computes each operation separately. Apple clang on arm64 otherwise fuses a*b+c
        # into FMA, which moves the reference results past the 1e-5 parity tolerance.
        for path in (work / "reference.c", FIXTURES / "images.c", FIXTURES / "audio.c"):
            subprocess.run(["clang", "-O2", "-ffp-contract=off", "-I", source, "-c", path, "-o", path.stem + ".o"],
                           check=True, cwd=work)
        # Do not replace the implementation's audio.o in the archive.
        (work / "audio.o").rename(work / "callback_test.o")
        subprocess.run(["ar", "rcs", lib, "reference.o", "images.o", "callback_test.o"], check=True, cwd=work)
        env = dict(os.environ, ALSA_CONFIG_PATH=str(ROOT / "tools/asound.conf"))
        subprocess.run(["blood", "test", "--engine", "native"], check=True, cwd=work, env=env)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path, help="directory containing raylib.h")
    compare(parser.parse_args().source.resolve())
