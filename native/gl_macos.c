// macOS's OpenGL framework stops at 4.1. The Blood backend declares these
// 4.2/4.3 entry points for the compute path, which runs only when OpenGL 4.3 is
// selected. The Makefile rejects OPENGL=43 on macOS, so these stubs are never
// reached there; they abort if that guard is ever bypassed.
#include <stdio.h>
#include <stdlib.h>

static void unavailable(const char *name) {
    fprintf(stderr, "%s requires OpenGL 4.3, which macOS does not provide\n", name);
    abort();
}

void glDispatchCompute(unsigned int x, unsigned int y, unsigned int z) {
    (void)x; (void)y; (void)z;
    unavailable("glDispatchCompute");
}

void glMemoryBarrier(unsigned int barriers) {
    (void)barriers;
    unavailable("glMemoryBarrier");
}

void glBindImageTexture(unsigned int unit, unsigned int texture, int level, unsigned char layered,
                        int layer, unsigned int access, unsigned int format) {
    (void)unit; (void)texture; (void)level; (void)layered; (void)layer; (void)access; (void)format;
    unavailable("glBindImageTexture");
}

void glClearBufferData(unsigned int target, unsigned int internalformat, unsigned int format,
                       unsigned int type, const void *data) {
    (void)target; (void)internalformat; (void)format; (void)type; (void)data;
    unavailable("glClearBufferData");
}
