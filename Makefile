RAYLIB ?= $(if $(wildcard ../raylib/src/raylib.h),../raylib,.deps/raylib)
RAYLIB_REV := 19358c40d7bd5bccc1e89676cd445aa78e94795b
SRC := $(RAYLIB)/src
BUILD := build
OPENGL ?= 33
ifeq ($(filter $(OPENGL),33 43),)
$(error OPENGL must be 33 or 43)
endif
UNAME_S := $(shell uname -s)
ifeq ($(UNAME_S),Darwin)
# GLFW selects Cocoa from __APPLE__. rglfw.c includes Objective-C sources, and
# the macOS OpenGL framework stops at 4.1, so compute shaders are unavailable.
ifeq ($(OPENGL),43)
$(error OPENGL=43 is not available on macOS; use OPENGL=33)
endif
GLFW_PLATFORM :=
RGLFW_LANG := -x objective-c
XVFB :=
MODULES_OS := gl_macos
# Match the deployment target that Blood links with, so the objects raise no warnings.
MACOS_MIN ?= 15.0
else
GLFW_PLATFORM := -D_GLFW_X11
XVFB := xvfb-run -a
MODULES_OS :=
endif
CFLAGS ?= -O2
ifeq ($(UNAME_S),Darwin)
CFLAGS += -mmacosx-version-min=$(MACOS_MIN)
endif
CPPFLAGS += -I$(SRC) -I$(SRC)/external/glfw/include -DPLATFORM_DESKTOP_GLFW \
            -DGRAPHICS_API_OPENGL_$(OPENGL) $(GLFW_PLATFORM) -DSUPPORT_CAMERA_SYSTEM=0
MODULES := mesh core rglfw rtextures text audio platform layout safe pixels texture callbacks $(MODULES_OS)
OBJECTS := $(addprefix $(BUILD)/,$(addsuffix .o,$(MODULES)))
DEMO := $(BUILD)/raylib-demo
EXAMPLES := $(BUILD)/raylib-examples
STUDIES := shader 8080 ui animation multiplayer mandelbrot

.PHONY: all backend test check clean generate build demo smoke verify verify-api verify-safety compare fetch FORCE
.PHONY: examples gallery $(STUDIES) capture
all: test

# Fetch the pinned src directory when no sibling raylib checkout is available.
fetch:
	@test ! -e .deps/raylib || { echo ".deps/raylib already exists"; exit 1; }
	git init -q --initial-branch=main .deps/raylib
	git -C .deps/raylib remote add origin https://github.com/raysan5/raylib.git
	git -C .deps/raylib sparse-checkout set src
	git -C .deps/raylib fetch --depth 1 --filter=blob:none origin $(RAYLIB_REV)
	git -C .deps/raylib checkout --detach FETCH_HEAD

backend: $(BUILD)/libraylib_backend.a
$(BUILD)/libraylib_backend.a: $(OBJECTS)
	rm -f $@
	$(AR) rcs $@ $^

# Recompile when switching raylib trees, compilers or build flags.
$(BUILD)/config: FORCE
	@test -f "$(SRC)/raylib.h" || { echo "Missing raylib sources. Set RAYLIB or run make fetch."; exit 1; }
	@mkdir -p $(BUILD)
	@echo "$(CC) $(CPPFLAGS) $(CFLAGS) $(MODULES)" > $@.tmp
	@cmp -s $@.tmp $@ || cp $@.tmp $@
	@rm -f $@.tmp

vpath %.c native $(SRC)
$(BUILD)/rglfw.o: LANG_FLAGS := $(RGLFW_LANG)
$(BUILD)/%.o: %.c $(BUILD)/config
	$(CC) $(LANG_FLAGS) $(CPPFLAGS) $(CFLAGS) -std=gnu99 -fPIC -ffunction-sections -fdata-sections -MMD -MP -c $< -o $@

-include $(OBJECTS:.o=.d)

test: backend
	blood test

generate:
	python3 tools/generate.py $(SRC)

check: backend
	python3 tools/generate.py $(SRC) --check
	blood check
	blood lint

compare: backend
	python3 tools/compare.py $(SRC)

verify-safety: backend
	python3 tools/verify_safety.py

verify-api: backend
	python3 tools/verify_surface.py

build: backend
	blood build examples.main -o $(DEMO)

demo: build
	./$(DEMO)

examples: backend
	blood build examples.main --release -o $(EXAMPLES)

gallery $(STUDIES): examples
	./$(EXAMPLES) --$@ $(ARGS)

capture: examples
	python3 tools/capture_examples.py $(CAPTURE)

smoke: build
	$(XVFB) ./$(DEMO) --smoke $(if $(filter 43,$(OPENGL)),--compute)
	$(XVFB) ./$(DEMO) --one-frame
	ALSA_CONFIG_PATH="$(CURDIR)/tools/asound.conf" ./$(DEMO) --audio
	$(XVFB) sh -ec 'for name in $(STUDIES) gallery; do ./$(DEMO) --$$name --one-frame; done'

# Serialize Blood commands sharing the workspace store, even with make -j.
verify: backend
	$(MAKE) check
	$(MAKE) test
	$(MAKE) verify-safety
	$(MAKE) verify-api
	$(MAKE) compare
	$(MAKE) smoke

clean:
	rm -rf build
