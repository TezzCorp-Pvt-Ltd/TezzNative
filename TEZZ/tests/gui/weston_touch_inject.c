#include <libweston/libweston.h>
#include <wayland-server-protocol.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <time.h>
#include <unistd.h>

// Weston 14's compositor input hooks used by the synthetic touch fixture.
void weston_seat_init(struct weston_seat *, struct weston_compositor *, const char *);
int weston_seat_init_touch(struct weston_seat *);
int weston_seat_init_pointer(struct weston_seat *);
void weston_seat_release(struct weston_seat *);
struct weston_touch_device *weston_touch_create_touch_device(struct weston_touch *, const char *, void *,
                                                             const struct weston_touch_device_ops *);
void weston_touch_device_destroy(struct weston_touch_device *);
void notify_touch_normalized(struct weston_touch_device *, const struct timespec *, int,
                            const struct weston_coord_global *, const struct weston_point2d_device_normalized *, int);
void notify_touch_frame(struct weston_touch_device *);
void notify_motion_absolute(struct weston_seat *, const struct timespec *, struct weston_coord_global);
void notify_button(struct weston_seat *, const struct timespec *, int32_t, enum wl_pointer_button_state);
void notify_pointer_frame(struct weston_seat *);

typedef struct {
    struct weston_seat seat;
    struct weston_touch_device *device;
    struct wl_event_source *source;
    struct wl_listener destroy;
    struct sockaddr_un address;
    int fd, bound, seat_ready, pointer_ready;
} TouchFixture;

static void release_fixture(TouchFixture *fixture) {
    if (fixture->source) wl_event_source_remove(fixture->source);
    if (fixture->device) weston_touch_device_destroy(fixture->device);
    if (fixture->seat_ready) weston_seat_release(&fixture->seat);
    if (fixture->fd >= 0) close(fixture->fd);
    if (fixture->bound) unlink(fixture->address.sun_path);
    free(fixture);
}

static void destroy_fixture(struct wl_listener *listener, void *data) {
    (void)data;
    TouchFixture *fixture = wl_container_of(listener, fixture, destroy);
    wl_list_remove(&listener->link);
    release_fixture(fixture);
}

static int target_position(TouchFixture *fixture, int width, int height, struct weston_coord_global *position){
    struct weston_view *view;
    wl_list_for_each(view,&fixture->seat.compositor->view_list,link){
        struct weston_surface *surface = view->surface;
        if (surface->width != width || surface->height != height || !surface->is_mapped ||
            !surface->role_name || strcmp(surface->role_name,"xdg_toplevel")) continue;
        struct weston_coord_surface relative = {.c=position->c,.coordinate_space_id=surface};
        *position = weston_coord_surface_to_global(view,relative);
        return 1;
    }
    return 0;
}

static int receive_touch(int fd, uint32_t mask, void *data) {
    (void)mask;
    TouchFixture *fixture = data;
    char command[64], action;
    int id, x, y, width = 0, height = 0;
    ssize_t size = recv(fd, command, sizeof(command) - 1, 0);
    if (size <= 0) return 0;
    command[size] = 0;
    int fields = sscanf(command,"%c %d %d %d %d %d",&action,&id,&x,&y,&width,&height);
    if ((fields != 4 && fields != 6) || id < 0) return 0;
    struct timespec time;
    if (clock_gettime(CLOCK_MONOTONIC,&time) != 0) return 0;
    struct weston_coord_global position = {.c={x,y}};
    if (fields == 6 && (!fixture->pointer_ready || width <= 0 || height <= 0 ||
        !target_position(fixture,width,height,&position))) return 0;
    if (action == 'P' || action == 'B'){
        if (!fixture->pointer_ready) return 0;
        if (action == 'P') notify_motion_absolute(&fixture->seat,&time,position);
        else if (x == 0 || x == 1) notify_button(&fixture->seat,&time,id,
            x ? WL_POINTER_BUTTON_STATE_PRESSED : WL_POINTER_BUTTON_STATE_RELEASED);
        notify_pointer_frame(&fixture->seat);
        return 0;
    }
    int type;
    switch (action) {
        case 'D': type = WL_TOUCH_DOWN; break;
        case 'M': type = WL_TOUCH_MOTION; break;
        case 'U': type = WL_TOUCH_UP; break;
        default: return 0;
    }
    notify_touch_normalized(fixture->device, &time, id, type == WL_TOUCH_UP ? NULL : &position, NULL, type);
    notify_touch_frame(fixture->device);
    return 0;
}

WL_EXPORT int wet_module_init(struct weston_compositor *compositor, int *argc, char *argv[]) {
    (void)argc;
    (void)argv;
    const char *runtime = getenv("XDG_RUNTIME_DIR");
    if (!runtime) return -1;
    TouchFixture *fixture = calloc(1, sizeof(*fixture));
    if (!fixture) return -1;
    fixture->fd = -1;
    fixture->address.sun_family = AF_UNIX;
    int length = snprintf(fixture->address.sun_path, sizeof(fixture->address.sun_path), "%s/touch-inject", runtime);
    if (length < 0 || (size_t)length >= sizeof(fixture->address.sun_path)) goto fail;
    fixture->fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (fixture->fd < 0 || bind(fixture->fd, (struct sockaddr *)&fixture->address, sizeof(fixture->address))) goto fail;
    fixture->bound = 1;
    weston_seat_init(&fixture->seat, compositor, "TezzNative test touchscreen");
    fixture->seat_ready = 1;
    if (getenv("TN_WESTON_TEST_POINTER")){
        if (weston_seat_init_pointer(&fixture->seat) < 0) goto fail;
        fixture->pointer_ready = 1;
    }
    if (weston_seat_init_touch(&fixture->seat) < 0) goto fail;
    fixture->device = weston_touch_create_touch_device(fixture->seat.touch_state, "tezz-test-touch", NULL, NULL);
    if (!fixture->device) goto fail;
    fixture->source = wl_event_loop_add_fd(wl_display_get_event_loop(compositor->wl_display),
                                          fixture->fd, WL_EVENT_READABLE, receive_touch, fixture);
    if (!fixture->source || !weston_compositor_add_destroy_listener_once(compositor, &fixture->destroy, destroy_fixture))
        goto fail;
    return 0;
fail:
    release_fixture(fixture);
    return -1;
}
