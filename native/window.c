// Accessors for fields shared with GLFW callbacks in rcore_desktop_glfw.c.
// Keep an owned title after the temporary Blood C string leaves scope.
static char *window_title;
void brl_title(const char *text) {
    char *copy = malloc(strlen(text) + 1);
    if (!copy) return;
    strcpy(copy, text);
    free(window_title);
    CORE.Window.title = window_title = copy;
}

typedef struct {
    bool ready, close, resized, hidden, inside;
} DesktopStatus;
DesktopStatus brl_desktop_status(void) {
    return (DesktopStatus){ CORE.Window.ready, CORE.Window.shouldClose, CORE.Window.resizedLastFrame,
                            CORE.Input.Mouse.cursorHidden, CORE.Input.Mouse.cursorOnScreen };
}
void brl_clear_context(void) {
    CORE = (CoreData){0};
    platform.handle = NULL;
    free(window_title);
    window_title = NULL;
    brl_event_sink(NULL);
}
void brl_store_flags(unsigned int flags) { CORE.Window.flags = flags; }
void brl_store_screen(int w, int h) { CORE.Window.screen = (Size){w, h}; }
void brl_store_render(int w, int h) { CORE.Window.render = (Size){w, h}; }
void brl_store_position(int x, int y) { CORE.Window.position = (Point){x, y}; }
void brl_store_scale(Matrix scale) { CORE.Window.screenScale = scale; }
unsigned int brl_system_time(void) { return (unsigned int)time(NULL); }
Rectangle brl_font_rect(int index) {
    Font font = GetFontDefault();
    return (font.recs && index >= 0 && index < font.glyphCount) ? font.recs[index] : (Rectangle){0};
}
GLFWwindow *brl_window(void) { return platform.handle; }
typedef struct { int min_w, min_h, max_w, max_h; } WindowLimits;
WindowLimits brl_limits(void) {
    return (WindowLimits){CORE.Window.screenMin.width, CORE.Window.screenMin.height,
                          CORE.Window.screenMax.width, CORE.Window.screenMax.height};
}
void brl_store_limits(WindowLimits l) {
    CORE.Window.screenMin = (Size){l.min_w, l.min_h};
    CORE.Window.screenMax = (Size){l.max_w, l.max_h};
}
GLFWmonitor *brl_monitor(int index) {
    int count = 0;
    GLFWmonitor **list = glfwGetMonitors(&count);
    return index >= 0 && index < count ? list[index] : NULL;
}
GLFWvidmode brl_video_mode(GLFWmonitor *monitor) {
    const GLFWvidmode *mode = glfwGetVideoMode(monitor);
    return mode ? *mode : (GLFWvidmode){0};
}

bool brl_begin_poll(void) {
    CORE.Window.resizedLastFrame = false;
    return CORE.Window.eventWaiting;
}
void brl_store_close(bool close) { CORE.Window.shouldClose = close; }
typedef struct { bool ready; int axes; } PadStatus;
PadStatus brl_pad_status(int pad) {
    if (pad < 0 || pad >= MAX_GAMEPADS) return (PadStatus){0};
    return (PadStatus){ CORE.Input.Gamepad.ready[pad], CORE.Input.Gamepad.axisCount[pad] };
}

void brl_sleep_time(int64_t seconds, int64_t nanos) {
    struct timespec req = {seconds, nanos};
    while (nanosleep(&req, &req) == -1 && errno == EINTR) {}
}

void brl_extensions(void) { if (platform.handle) rlLoadExtensions((void *)glfwGetProcAddress); }

// GLFW copies the icon pixels before returning. Both slices are call-scoped.
void brl_window_icons(const int *sizes, size_t dims, unsigned char *pixels, size_t bytes) {
    // Cocoa windows have no icons; the Dock icon comes from the app bundle. GLFW would report an error.
#if defined(__APPLE__)
    (void)sizes; (void)dims; (void)pixels; (void)bytes;
    return;
#else
    if (!platform.handle || dims % 2 || dims/2 > INT32_MAX) return;
    if (!dims) { glfwSetWindowIcon(platform.handle, 0, NULL); return; }
    GLFWimage *icons = calloc(dims/2, sizeof(*icons));
    if (!icons) return;
    size_t off = 0;
    for (size_t i = 0; i < dims/2; ++i) {
        int w = sizes[2*i], h = sizes[2*i + 1];
        if (w <= 0 || h <= 0 || (uint64_t)w*h*4 > bytes - off) { free(icons); return; }
        icons[i] = (GLFWimage){ w, h, pixels + off };
        off += (size_t)w*h*4;
    }
    glfwSetWindowIcon(platform.handle, (int)(dims/2), icons);
    free(icons);
#endif
}

bool brl_clipboard_pixels(unsigned char *pixels, size_t n, int w, int h, int format, int mips) {
    int size = GetPixelDataSize(w, h, format);
    if (!pixels || size <= 0 || (size_t)size > n) return false;
    return SetClipboardImage((Image){ pixels, w, h, mips, format });
}
