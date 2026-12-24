# raylib-blood

A Blood 0.0.19 port of [raylib 6.5-dev](https://github.com/raysan5/raylib/tree/19358c40d7bd5bccc1e89676cd445aa78e94795b) for Linux and macOS desktops using GLFW and OpenGL. Linux uses X11; macOS uses Cocoa.

The library exposes all 943 functions in the five headers listed below. **No Blood source, example or test requires `std.Unsafe`.** Applications grant `raylib.Backend` for native operations. The **required C backend** builds from the pinned raylib source tree. The [API index](api.tsv) maps every upstream function to its Blood name and implementation. An entry marked `backend` goes through a generated Blood wrapper.

| Header | Public functions | Implemented in Blood | Forwarded to the backend |
| --- | ---: | ---: | ---: |
| raylib.h | 620 | 592 | 28 |
| raymath.h | 146 | 146 | 0 |
| rcamera.h | 12 | 12 | 0 |
| rgestures.h | 1 | 1 | 0 |
| rlgl.h | 164 | 136 | 28 |
| **Total** | **943** | **887** | **56** |

Blood implements the frame loop, input polling, recording and replay, cameras, math, gestures, shapes, collisions, CPU image processing, text layout, texture management, procedural meshes, animation, model drawing, wave conversion, audio controls and much of rlgl. Blood implementations can call native primitives like OpenGL, stb and miniaudio.

The backend provides platform initialization and callbacks, some window operations, shared renderer state, GL setup and batch submission, the built-in font, format decoders, audio mixing and music streaming. It builds from source without a system raylib installation. The tested platforms are Linux x86-64 and macOS on Apple silicon. Other platforms and the complete upstream example collection remain unported.

## Run the examples

[![The raylib example launcher showing Liquid Ruby, Plasma, Pulse, Night Flight, Solar Rush and Mandelbrot](examples/media/gallery.png)](examples/README.md)

Run `make gallery` to open the six interactive examples. Use the arrow keys and Enter, click a thumbnail, or press 1 through 6. Escape returns to the gallery. The [example guide](examples/README.md) includes controls, source, full-size screenshots, videos and instructions for network play.

Install [Blood 0.0.19](https://github.com/anomalyco/blood/releases), Clang 16 or newer, Make, Python 3.10 or newer and the development libraries for X11 and OpenGL. On macOS, the Xcode Command Line Tools (`xcode-select --install`) supply Clang, Make and the OpenGL, Cocoa and CoreAudio frameworks; no X11 packages are needed. On Ubuntu the following packages also provide the headless test tools.

```sh
sudo apt-get install build-essential clang python3 git libx11-dev libxrandr-dev \
    libxinerama-dev libxcursor-dev libxi-dev libgl-dev libgl1-mesa-dri \
    libasound2t64 xvfb xauth
```

By default Make reads `../raylib/src`. Use the source revision `19358c40d7bd5bccc1e89676cd445aa78e94795b`. If you have no sibling checkout, run `make fetch` once to download that revision into `.deps/raylib`. Set `RAYLIB=/path/to/raylib` to select a different checkout.

```sh
make -j3 gallery
```

The original Wave Field demo is still available through `make demo`. Press **Space** to pause, **Left** and **Right** to rotate the camera, and **Escape** to exit. Wave Field builds its scene at runtime and needs no asset files.

OpenGL 3.3 is the default. Use `make -j3 OPENGL=43 verify` for the OpenGL 4.3 build and its compute shader test. Keep `OPENGL=43` on subsequent Make commands to retain that configuration. macOS provides OpenGL only up to 4.1, so the Makefile rejects `OPENGL=43` there.

## Use the library

Run `make backend` once before invoking Blood directly. The root package is a library named `raylib`. The [example package](examples/package.blood) uses `Dep { name: "raylib", allow_ffi: true }` in the same [workspace](workspace.blood). This authorizes the library to link its native dependencies. The executable needs no FFI declaration of its own to run this window loop.

```blood
namespace examples

pub fn main() {
    provide { raylib.Backend } {
        raylib.init_window(800, 450, "Hello from Blood")
        defer raylib.close_window()
        raylib.set_target_fps(60)
        while !raylib.window_should_close() {
            raylib.begin_drawing()
            raylib.clear_background(raylib.RAYWHITE)
            raylib.draw_circle(400, 200, 60.0, raylib.BLUE)
            raylib.draw_text("Hello from Blood", 300, 300, 24, raylib.DARKGRAY)
            raylib.end_drawing()
        }
    }
}
```

Use `blood show --sig raylib.draw_texture_pro` to inspect a signature. The [interactive example](examples/src/window.blood) and [integration tests](examples/src/smoke.blood) cover models, render targets, shaders and sound.

## Ownership and migration

The Blood names still correspond to the [upstream API](api.tsv). Signatures that originally exposed pointers have changed. Pass slices to borrow data, `mut` for in-place operations and `move` to transfer ownership. Math and most operations on owned pixels run without any service grant.

| Resource | Create and use | Release |
| --- | --- | --- |
| CPU images and waves | `load_image`, `image_from_bytes`, `load_wave` or `wave_from_bytes`. Borrow with `image_bytes`, `image_bytes_mut` or `wave_data`. | Automatic at scope exit. Use `unload_image(move image)` or `unload_wave(move wave)` to release earlier. |
| Textures and shaders | Load an `OwnedTexture` or `OwnedShader`. Pass `texture_view(owner)` or `shader_view(owner)` to draw calls. | `unload_texture(move owner)` or `unload_shader(move owner)` |
| Font and render target | A `Font` owns its glyph data. A `RenderTexture` owns its attachments. Borrow with `font_texture(font)` or `render_texture_color(target)`. | `unload_font(move font)` or `unload_render_texture(move target)` |
| Meshes and models | `mesh_from_data(move data)` validates vertex channels. `load_model_from_mesh(move mesh)` transfers the mesh to the model. | Unload the final owner. A model releases the meshes and materials it owns. |
| Audio | `load_sound_alias` shares sample storage until the last owner releases it. `load_music_stream_from_memory` keeps a private copy for lazy reads. | Consume each stream, sound, alias or music owner before closing the device. |
| Automation | `begin_recording(frame)` starts a session. `set_automation_event_list(list)` can seed a session with existing events. | `end_recording(move session)` returns a list. Borrow its contents with `automation_events(list)`. |
| Custom render batches | `rl_set_render_batch_active(batch)` selects a live batch. `rl_reset_render_batch()` restores the default. | `rl_unload_render_batch(move batch)` restores the default if the batch was active. |

Blood checks that each linear owner is consumed on every exit path. Use `defer` when you acquire the resource. In a function that runs after window initialization, the following code uploads an image once and borrows the texture on every frame.

```blood
priv fn show_texture() needs { raylib.Backend } {
    let image = raylib.gen_image_color(64, 64, raylib.BLUE)
    let owner = raylib.load_texture_from_image(image)
    defer raylib.unload_texture(move owner)
    raylib.unload_image(move image)

    while !raylib.window_should_close() {
        raylib.begin_drawing()
        raylib.clear_background(raylib.RAYWHITE)
        raylib.draw_texture(raylib.texture_view(owner), 12, 12, raylib.WHITE)
        raylib.end_drawing()
    }
}
```

### Data and callbacks

- `mem_alloc` and `mem_realloc` produce zero-initialized `Vec<u8>` storage and preserve existing bytes on resize. `load_file_data` returns a vector. `load_file_text` returns `Option<str>`, distinguishing missing or malformed files from empty text. Hash functions return fixed arrays. Directory enumeration skips names that cannot be represented in UTF-8.
- `load_image_colors`, `load_wave_samples`, `load_random_sequence` and `export_image_to_memory` return owned vectors. `image_copy` and `wave_copy` create independent buffers.
- Shader values use one `u32` word per component. Use `std.f32.to_bits` for floating-point data. The [smoke tests](examples/src/smoke.blood) exercise uniform writes, short buffers, framebuffer readback, PCM updates, streaming and compute shaders.
- `trace_log` accepts a finished message. Use Blood string interpolation or `text_format` with typed `FormatArg` values for common printf fields. The formatter supports integers, floating point, characters, strings and literal percent signs.
- Custom callback authors declare static `@c_fn` symbols in an FFI-enabled package. The registration functions accept typed `std.ffi.CFn` values. [File and trace tests](tools/compare/images.blood.in) show how to obtain them with `@c_symbol`. File loaders receive a path and an empty output slice to query the size, then a writable slice of that size. Return the same count or a negative value on failure. Text sizes exclude NUL. Register or clear these process-wide callbacks on the main thread while no matching operation is running.
- [Audio callbacks](tools/compare/audio.blood.in) receive a writable PCM byte slice or interleaved stereo floats. Use only the supplied slice during the callback. Keep mixer callbacks short and avoid calling back into the device while its lock is held. The adapter has 32 concurrent slots and reports failure with `false`. Stream release detaches its callbacks.

### Native boundary

Only the library can call the private operations of the generated `Backend` service. The generator rejects a new pointer-bearing wrapper until it has a checked Blood implementation. The compiler checks ownership and borrows in Blood. Native codecs, GLFW, OpenGL, miniaudio and the C adapters still have to honor their memory and threading contracts. Use trusted asset files, especially fonts.

Keep the window and graphics context alive through the release of graphics resources. Texture and shader descriptors are copyable GPU identifiers. Keep their owners live while a material uses them, or transfer a texture with `own_material_texture`. Low-level `rl_*` calls operate on driver IDs and require a valid context. The compiler cannot track copies of an integer ID or validate driver state.

## Verify the port

```sh
make -j3 verify
```

| Command | What it exercises |
| --- | --- |
| `make test` | Blood tests, including size and alignment checks for 39 shared records. No display needed. |
| `make check` | Header inventory, generated file consistency, `blood check` and `blood lint`. |
| `make verify-safety` | Audits Blood sources and callback templates. Runs an external client, then checks that invalid private calls, field writes, moves and borrows fail to compile. |
| `make verify-api` | Builds a separate consumer with no FFI declaration, checks all 943 linked symbols with `nm` and runs it with the device calls guarded. |
| `make compare` | Compares 14,016 math cases with the C header, 571 image cases byte for byte with the C module, plus file, trace and mixer callbacks. The audio test uses the ALSA null device. |
| `make smoke` | Runs window, input, rendering, shader and framebuffer checks under Xvfb, then opens the launcher and each example for one frame. Uses ALSA's null device for audio. On macOS, runs the same checks on the desktop display without Xvfb. |
| `make verify` | Runs all the checks above. |

The tests exercise selected behaviors. Linking every function does not establish runtime equivalence on every driver, codec or physical device. The default configuration follows the upstream codec switches. Lint reports advisory notes about record copies and adjacent arguments of the same type.

## Source layout

- [src](src) contains the Blood implementation and the generated `Backend` service.
- [native](native) contains the C adapters and accessors for state shared with upstream code. The Makefile deliberately omits `rshapes.c` and disables the C camera system.
- [tools/generate.py](tools/generate.py) reads the headers, runs the Clang preprocessor, detects handwritten implementations and emits the ABI, constants, wrappers, layout tests, package manifest and API index. Foreign declarations are grouped by subsystem in the `tools/*.in` files. Run `make generate` after changing those declarations or porting another function. Regeneration leaves handwritten modules alone.
- [tools/verify_safety.py](tools/verify_safety.py), [tools/verify_surface.py](tools/verify_surface.py) and [tools/compare.py](tools/compare.py) build temporary test packages under `build`. The C comparison code is excluded from the shipped backend.

This is an altered source port of raylib by Ramon Santamaria and contributors. See the [zlib license](LICENSE). Third-party libraries in the selected raylib checkout retain their own notices.
