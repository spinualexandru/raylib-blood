#!/usr/bin/env python3
"""Compile a consumer and verify that every indexed Blood call reached the linker."""
from pathlib import Path
import re
import shutil
import subprocess
import tempfile

root = Path(__file__).resolve().parents[1]
src = root / "src"

# Generated branches must obey the same ownership rules as real applications.
# The compiler rejects the probe if a new linear type lacks a disposal path.
release = {
    "AudioStream": "unload_audio_stream",
    "Font": "unload_font",
    "Material": "unload_material",
    "Mesh": "unload_mesh",
    "Model": "unload_model",
    "Music": "unload_music_stream",
    "OwnedShader": "unload_shader",
    "OwnedTexture": "unload_texture",
    "Recording": "end_recording",
    "RenderTexture": "unload_render_texture",
    "RlRenderBatch": "rl_unload_render_batch",
    "Sound": "unload_sound",
    "Vec<Material>": "unload_materials",
}


def stored_type(t):
    # A probe owns its arguments. Back temporary slice borrows with vectors.
    if t.startswith("[") and ";" not in t:
        t = f"Vec<{t[1:-1]}>"
    return re.sub(r"(?<![.\w])(?!(?:Option|Vec)\b)[A-Z]\w*", r"raylib.\g<0>", t)


def probe(name, fields, result, fallible):
    # Zero-argument functions also have a guard. A .None input has no payload
    # and makes it unnecessary to manufacture a texture, window or audio device.
    types, bindings, args, drops = [], [], [], []
    params = re.split(r", (?=(?:mut |move )?(?:r#)?\w+: )", fields) if fields else []
    for i, decl in enumerate(params):
        param, t = decl.split(": ", 1)
        mode = param.rpartition(" ")[0]
        var = f"a{i}"
        types.append(stored_type(t))
        bindings.append(var)
        args.append(f"{mode} {var}" if mode else var)
        if mode != "move" and t in release:
            drops.append(f"    raylib.{release[t]}(move {var})")

    def payload(items, empty):
        if not items:
            return empty
        return items[0] if len(items) == 1 else f"({', '.join(items)})"

    call = f"raylib.{name}({', '.join(args)})"
    if fallible:
        call = "try " + call
    answer = "result" if result in release else "_"
    if result in release:
        drops.append(f"    let _ = raylib.{release[result]}(move result)")
    return [
        f"priv fn probe_{name}(move input: Option<{payload(types, 'bool')}>) needs {{ raylib.Backend }} {{",
        f"    let .Some({payload(bindings, '_')}) = move input else {{ return }}",
        f"    let {answer} = {call}",
        *reversed(drops),
        "}",
    ]


def program(expected):
    code = ["namespace surface"]
    missing = set(expected)
    if len(missing) != len(expected):
        raise ValueError("duplicate public name in api.tsv")
    for path in sorted(src.glob("*.blood")):
        source = path.read_text()
        for signature in re.finditer(r"^pub fn (\w+)\(", source, re.M):
            name = signature[1]
            if name not in missing:
                continue
            missing.remove(name)
            # Function pointer arguments have their own parentheses.
            depth = 1
            end = signature.end()
            while depth:
                depth += (source[end] == "(") - (source[end] == ")")
                end += 1
            fields = " ".join(source[signature.end():end - 1].split())
            suffix = source[end:source.index("{", end)].strip()
            result = re.split(r"\b(?:needs|fails)\b", suffix)[0].removeprefix("->").strip()
            code.extend(probe(name, fields, result, "fails" in suffix))
    if missing:
        raise ValueError(f"missing declarations: {sorted(missing)}")
    code.extend(["pub fn main() {", "    provide { raylib.Backend } {"])
    code.extend(f"        probe_{name}(.None)" for name in expected)
    code.extend(["    }", "}"])
    return "\n".join(code) + "\n"


def verify():
    expected = [line.split("\t")[2] for line in (root / "api.tsv").read_text().splitlines()[1:]]
    with tempfile.TemporaryDirectory(dir=root / "build") as directory:
        work = Path(directory)
        shutil.copytree(src, work / "src", ignore=shutil.ignore_patterns("*_tests.blood"))
        shutil.copy(root / "package.blood", work)
        (work / "build").mkdir()
        shutil.copy(root / "build/libraylib_backend.a", work / "build")
        (work / "workspace.blood").write_text('Workspace { members: [".", "surface"] }\n')
        consumer = work / "surface"
        consumer.mkdir()
        (consumer / "package.blood").write_text(
            'Package { name: "surface", entry: "surface.main", '
            'deps: [Dep { name: "raylib", allow_ffi: true }] }\n')
        (consumer / "main.blood").write_text(program(expected))
        print(f"Linking {len(expected)} public functions from a separate package", flush=True)
        binary = work / "build/surface"
        subprocess.run(["blood", "build", "surface.main", "--dev", "--opt", "0", "--lto", "off",
                        "--symbols", "-o", binary], cwd=work, check=True)
        # Keep symbol checks independent of whether the guards run. Blood 0.0.19
        # mangles names as blood$<package>_<namespace>.<function>$<hash>.
        symbols = subprocess.check_output(["nm", "--defined-only", binary], text=True)
        # macOS prefixes C-visible symbols with an underscore, so allow an optional one.
        linked = set(re.findall(r"\s_?blood\$raylib_raylib\.(\w+)\$", symbols))
        missing = set(expected) - linked
        if missing:
            raise RuntimeError(f"public symbols missing from the linked binary: {sorted(missing)}")
        subprocess.run([binary], cwd=work, check=True)
        print(f"Verified {len(expected)} linked functions")


if __name__ == "__main__":
    verify()
