/* buggybot-windowcast <window-uuid>
 * Asks KWin to stream one window to PipeWire and prints the PipeWire node id.
 * The stream lives until stdin closes or the window goes away (then "closed" is printed).
 * KWin only offers this protocol to programs with a .desktop permission entry, hence a separate binary. */
#include <poll.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <wayland-client.h>
#include "zkde-screencast.h"

static struct zkde_screencast_unstable_v1 *cast;
static int done, status;

static void on_closed(void *d, struct zkde_screencast_stream_unstable_v1 *s) { puts("closed"); done = 1; }
static void on_created(void *d, struct zkde_screencast_stream_unstable_v1 *s, uint32_t node) { printf("node %u\n", node); }
static void on_failed(void *d, struct zkde_screencast_stream_unstable_v1 *s, const char *e) {
    printf("error %s\n", e);
    done = status = 1;
}
static const struct zkde_screencast_stream_unstable_v1_listener stream_l = {on_closed, on_created, on_failed};

static void on_global(void *d, struct wl_registry *r, uint32_t name, const char *iface, uint32_t version) {
    if (!strcmp(iface, zkde_screencast_unstable_v1_interface.name))
        cast = wl_registry_bind(r, name, &zkde_screencast_unstable_v1_interface, 1);
}
static void on_global_remove(void *d, struct wl_registry *r, uint32_t name) {}
static const struct wl_registry_listener registry_l = {on_global, on_global_remove};

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (argc != 2) return fputs("usage: buggybot-windowcast <window-uuid>\n", stderr), 2;
    struct wl_display *dpy = wl_display_connect(NULL);
    if (!dpy) return puts("error no Wayland session"), 1;
    wl_registry_add_listener(wl_display_get_registry(dpy), &registry_l, NULL);
    wl_display_roundtrip(dpy);
    if (!cast) return puts("error KWin does not allow BuggyBot to record windows (run install.sh again)"), 1;
    struct zkde_screencast_stream_unstable_v1 *s = zkde_screencast_unstable_v1_stream_window(
        cast, argv[1], ZKDE_SCREENCAST_UNSTABLE_V1_POINTER_EMBEDDED);
    zkde_screencast_stream_unstable_v1_add_listener(s, &stream_l, NULL);

    struct pollfd p[2] = {{wl_display_get_fd(dpy), POLLIN, 0}, {STDIN_FILENO, POLLIN, 0}};
    while (!done) {
        wl_display_flush(dpy);
        if (poll(p, 2, -1) < 0) break;
        if (p[1].revents) break; /* the app closed our stdin or died */
        if (p[0].revents && wl_display_dispatch(dpy) < 0) break;
    }
    return status;
}
