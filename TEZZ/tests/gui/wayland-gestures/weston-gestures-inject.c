// Weston 14 fixture for the Wayland pointer gesture protocol and two-axis scroll.
#include <libweston/libweston.h>
#include <wayland-server-protocol.h>
#include <stdlib.h>
#include "pointer-gestures-server.h"

void weston_seat_init(struct weston_seat *, struct weston_compositor *, const char *);
int weston_seat_init_pointer(struct weston_seat *);
void weston_seat_release(struct weston_seat *);

typedef struct {
    struct weston_compositor *compositor;
    struct weston_seat seat;
    struct wl_global *global;
    struct wl_event_source *timer;
    struct wl_listener destroy;
    struct wl_listener pointer_destroy;
    struct wl_resource *pointer;
    struct wl_resource *pinch;
    int delivered;
} GestureFixture;

static void release_pinch(struct wl_resource *resource){
    GestureFixture *fixture = wl_resource_get_user_data(resource);
    fixture->pinch = NULL;
    if (fixture->pointer){
        wl_list_remove(&fixture->pointer_destroy.link);
        fixture->pointer = NULL;
    }
}

static void release_pointer(struct wl_listener *listener, void *data){
    (void)data;
    GestureFixture *fixture = wl_container_of(listener, fixture, pointer_destroy);
    wl_list_remove(&listener->link);
    fixture->pointer = NULL;
}

static void destroy_resource(struct wl_client *client, struct wl_resource *resource){
    (void)client;
    wl_resource_destroy(resource);
}

static const struct zwp_pointer_gesture_pinch_v1_interface pinch_methods = {
    .destroy=destroy_resource
};

static void get_pinch(struct wl_client *client, struct wl_resource *manager, uint32_t id, struct wl_resource *pointer){
    GestureFixture *fixture = wl_resource_get_user_data(manager);
    if (fixture->pinch) return;
    fixture->pinch = wl_resource_create(client, &zwp_pointer_gesture_pinch_v1_interface, 1, id);
    if (!fixture->pinch){ wl_client_post_no_memory(client); return; }
    fixture->pointer = pointer;
    fixture->pointer_destroy.notify = release_pointer;
    wl_resource_add_destroy_listener(pointer, &fixture->pointer_destroy);
    wl_resource_set_implementation(fixture->pinch, &pinch_methods, fixture, release_pinch);
}

static const struct zwp_pointer_gestures_v1_interface manager_methods = {
    .get_pinch_gesture=get_pinch
};

static void bind_manager(struct wl_client *client, void *data, uint32_t version, uint32_t id){
    (void)version;
    struct wl_resource *resource = wl_resource_create(client, &zwp_pointer_gestures_v1_interface, 1, id);
    if (!resource){ wl_client_post_no_memory(client); return; }
    wl_resource_set_implementation(resource, &manager_methods, data, NULL);
}

static int inject_gesture(void *data){
    GestureFixture *fixture = data;
    struct wl_resource *surface = NULL;
    if (fixture->pinch && fixture->pointer){
        struct wl_client *client = wl_resource_get_client(fixture->pinch);
        struct weston_view *view;
        wl_list_for_each(view, &fixture->compositor->view_list, link){
            struct weston_surface *target = view->surface;
            if (target->resource && target->is_mapped && wl_resource_get_client(target->resource) == client){
                surface = target->resource;
                break;
            }
        }
    }
    if (!surface) {
        wl_event_source_timer_update(fixture->timer, 20);
        return 0;
    }
    if (fixture->delivered) return 0;
    fixture->delivered = 1;
    uint32_t serial = wl_display_next_serial(fixture->compositor->wl_display);
    struct wl_resource *pointer = fixture->pointer;
    struct wl_resource *pinch = fixture->pinch;
    wl_pointer_send_enter(pointer, serial, surface, wl_fixed_from_int(40), wl_fixed_from_int(60));
    wl_pointer_send_axis_source(pointer, WL_POINTER_AXIS_SOURCE_FINGER);
    wl_pointer_send_axis(pointer, 10, WL_POINTER_AXIS_HORIZONTAL_SCROLL, wl_fixed_from_int(8));
    wl_pointer_send_axis(pointer, 10, WL_POINTER_AXIS_VERTICAL_SCROLL, wl_fixed_from_int(12));
    wl_pointer_send_frame(pointer);
    zwp_pointer_gesture_pinch_v1_send_begin(pinch, serial, 20, surface, 2);
    zwp_pointer_gesture_pinch_v1_send_update(pinch, 21, wl_fixed_from_int(16), wl_fixed_from_int(-8),
                                             wl_fixed_from_double(1.5), wl_fixed_from_double(9.5));
    zwp_pointer_gesture_pinch_v1_send_end(pinch, serial, 22, 1);
    zwp_pointer_gesture_pinch_v1_send_begin(pinch, serial, 30, surface, 3);
    zwp_pointer_gesture_pinch_v1_send_end(pinch, serial, 31, 0);
    return 0;
}

static void destroy_fixture(struct wl_listener *listener, void *data){
    (void)data;
    GestureFixture *fixture = wl_container_of(listener, fixture, destroy);
    wl_list_remove(&listener->link);
    if (fixture->pinch) wl_resource_destroy(fixture->pinch);
    wl_event_source_remove(fixture->timer);
    wl_global_destroy(fixture->global);
    weston_seat_release(&fixture->seat);
    free(fixture);
}

WL_EXPORT int wet_module_init(struct weston_compositor *compositor, int *argc, char *argv[]){
    (void)argc; (void)argv;
    GestureFixture *fixture = calloc(1, sizeof *fixture);
    if (!fixture) return -1;
    fixture->compositor = compositor;
    weston_seat_init(&fixture->seat, compositor, "TezzNative gesture test seat");
    if (weston_seat_init_pointer(&fixture->seat) < 0) goto fail;
    fixture->global = wl_global_create(compositor->wl_display, &zwp_pointer_gestures_v1_interface, 1, fixture, bind_manager);
    if (!fixture->global) goto fail;
    fixture->timer = wl_event_loop_add_timer(wl_display_get_event_loop(compositor->wl_display), inject_gesture, fixture);
    if (!fixture->timer || !weston_compositor_add_destroy_listener_once(compositor, &fixture->destroy, destroy_fixture)) goto fail;
    wl_event_source_timer_update(fixture->timer, 20);
    return 0;
fail:
    if (fixture->timer) wl_event_source_remove(fixture->timer);
    if (fixture->global) wl_global_destroy(fixture->global);
    weston_seat_release(&fixture->seat);
    free(fixture);
    return -1;
}
