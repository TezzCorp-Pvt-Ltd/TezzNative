#define _DEFAULT_SOURCE
#define _POSIX_C_SOURCE 200809L
#include <X11/Xlib.h>
#include <X11/Xutil.h>
#include <X11/Xatom.h>
#include <X11/keysym.h>
#include <X11/extensions/shape.h>
#include <X11/extensions/Xrender.h>
#include <dlfcn.h>
#include <errno.h>
#include <ifaddrs.h>
#include <inttypes.h>
#include <net/if.h>
#include <poll.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <strings.h>
#include <time.h>

#include "../TEZZC/src/host_gui_liquid.h"

enum { width = 148, height = 30, rim = height / 5, span = width + 2 * rim };

typedef struct { unsigned int index; uint64_t rx, tx; } Counters;
typedef struct {
    Display *display;
    Window root, window;
    Colormap colormap;
    GC gc;
    XFontStruct *font;
    XImage *frame;
    Atom close;
    int alpha, can_capture, dark;
    int x, y, drag_x, drag_y, dragging, running;
    uint32_t backdrop[span * (height + 2 * rim)];
    char up[16], down[16];
} Meter;

static uint64_t milliseconds(void) {
    struct timespec now;
    clock_gettime(CLOCK_MONOTONIC, &now);
    return (uint64_t)now.tv_sec * 1000 + (uint64_t)now.tv_nsec / 1000000;
}

static int read_counter(const char *interface, const char *stat, uint64_t *value) {
    char path[128];
    int n = snprintf(path, sizeof(path), "/sys/class/net/%s/statistics/%s", interface, stat);
    if (n < 0 || (size_t)n >= sizeof(path)) return 0;
    FILE *file = fopen(path, "r");
    if (!file) return 0;
    int found = fscanf(file, "%" SCNu64, value);
    fclose(file);
    return found == 1;
}

static unsigned int route(const char *path, int ipv6, char name[IFNAMSIZ]) {
    FILE *file = fopen(path, "r");
    if (!file) return 0;
    char row[256], candidate[IFNAMSIZ];
    unsigned int best = 0, metric = UINT32_MAX;
    while (fgets(row, sizeof(row), file)) {
        unsigned int flags, cost;
        if (ipv6) {
            unsigned int prefix, source_prefix;
            if (sscanf(row, "%*32s %x %*32s %x %*32s %x %*x %*x %x %15s",
                       &prefix, &source_prefix, &cost, &flags, candidate) != 5 ||
                prefix != 0 || source_prefix != 0 || (flags & 0x200u)) continue;
        } else {
            unsigned long destination;
            if (sscanf(row, "%15s %lx %*x %x %*u %*u %u",
                       candidate, &destination, &flags, &cost) != 4 || destination != 0) continue;
        }
        if (!(flags & 1) || strcmp(candidate, "lo") == 0 || (best && cost >= metric)) continue;
        unsigned int index = if_nametoindex(candidate);
        if (index) {
            best = index;
            metric = cost;
            strcpy(name, candidate);
        }
    }
    fclose(file);
    return best;
}

static Counters sample(void) {
    char name[IFNAMSIZ] = {0};
    Counters result = {0};
    result.index = route("/proc/net/route", 0, name);
    if (!result.index) result.index = route("/proc/net/ipv6_route", 1, name);
    if (!result.index) {
        struct ifaddrs *interfaces = NULL;
        if (getifaddrs(&interfaces) != 0) return result;
        for (const struct ifaddrs *it = interfaces; it; it = it->ifa_next) {
            unsigned int flags = it->ifa_flags;
            if ((flags & (IFF_UP | IFF_RUNNING | IFF_LOOPBACK)) != (IFF_UP | IFF_RUNNING)) continue;
            unsigned int index = if_nametoindex(it->ifa_name);
            if (!index || (result.index && index >= result.index)) continue;
            result.index = index;
            strcpy(name, it->ifa_name);
        }
        freeifaddrs(interfaces);
    }
    if (!result.index || !read_counter(name, "rx_bytes", &result.rx) ||
        !read_counter(name, "tx_bytes", &result.tx)) return (Counters){0};
    return result;
}

static void format_rate(char buffer[16], uint64_t bytes, uint64_t elapsed) {
    double rate = (double)bytes * 8.0 / (double)elapsed;
    const char units[] = "KMGT";
    unsigned int unit = 0;
    while (rate >= 999.95 && unit < 3) {
        rate /= 1000;
        ++unit;
    }
    snprintf(buffer, 16, "%.1f %c/s", fmin(rate, 999.9), units[unit]);
}

static int dark_theme(const char *name) {
    for (; name && *name; ++name)
        if (strncasecmp(name, "dark", 4) == 0) return 1;
    return 0;
}

/* X11 has no shared light/dark preference. Consult GNOME's native setting
   when its schema is present, and accept an explicit GTK_THEME when set. */
static int dark_preference(void) {
    const char *theme = getenv("GTK_THEME");
    if (theme && *theme) return dark_theme(theme);
    static void *gio;
    static int attempted;
    if (!attempted) {
        attempted = 1;
        gio = dlopen("libgio-2.0.so.0", RTLD_LAZY | RTLD_LOCAL);
    }
    if (!gio) return 1;
    void *(*get_source)(void) = dlsym(gio, "g_settings_schema_source_get_default");
    void *(*lookup)(void *, const char *, int) = dlsym(gio, "g_settings_schema_source_lookup");
    int (*has_key)(void *, const char *) = dlsym(gio, "g_settings_schema_has_key");
    void *(*open)(void *, void *, const char *) = dlsym(gio, "g_settings_new_full");
    char *(*read)(void *, const char *) = dlsym(gio, "g_settings_get_string");
    void (*drop_schema)(void *) = dlsym(gio, "g_settings_schema_unref");
    void (*drop_object)(void *) = dlsym(gio, "g_object_unref");
    void (*drop_string)(void *) = dlsym(gio, "g_free");
    if (!get_source || !lookup || !has_key || !open || !read || !drop_schema || !drop_object || !drop_string)
        return 1;
    void *source = get_source();
    void *schema = source ? lookup(source, "org.gnome.desktop.interface", 1) : NULL;
    if (!schema) return 1;
    int dark = 1;
    if (has_key(schema, "color-scheme")) {
        void *settings = open(schema, NULL, NULL);
        char *scheme = read(settings, "color-scheme");
        dark = scheme && strcmp(scheme, "prefer-dark") == 0;
        if (scheme && strcmp(scheme, "default") == 0 && has_key(schema, "gtk-theme")) {
            char *gtk_theme = read(settings, "gtk-theme");
            dark = dark_theme(gtk_theme);
            drop_string(gtk_theme);
        }
        drop_string(scheme);
        drop_object(settings);
    }
    drop_schema(schema);
    return dark;
}

static unsigned long to_mask(unsigned int channel, unsigned long mask) {
    if (!mask) return 0;
    unsigned long scale = mask & (~mask + 1);
    return ((channel * (mask / scale) + 127) / 255) * scale;
}

static unsigned int from_mask(unsigned long pixel, unsigned long mask) {
    if (!mask) return 0;
    unsigned long scale = mask & (~mask + 1);
    return (unsigned int)(((pixel & mask) / scale) * 255 / (mask / scale));
}

static unsigned long native_pixel(const Meter *meter, uint32_t rgb) {
    const XImage *image = meter->frame;
    unsigned long pixel = to_mask((rgb >> 16) & 255, image->red_mask) |
                          to_mask((rgb >> 8) & 255, image->green_mask) |
                          to_mask(rgb & 255, image->blue_mask);
    return meter->alpha ? pixel | (rgb & 0xff000000u) : pixel;
}

static int screenshot_error(Display *display, XErrorEvent *error) {
    (void)display;
    (void)error;
    return 0;
}

static int capture_strip(Meter *meter, int left, int top, int w, int h) {
    int (*previous)(Display *, XErrorEvent *) = XSetErrorHandler(screenshot_error);
    XImage *strip = XGetImage(meter->display, meter->root, meter->x - rim + left,
                             meter->y - rim + top, (unsigned int)w, (unsigned int)h, AllPlanes, ZPixmap);
    XSetErrorHandler(previous);
    if (!strip) return 0;
    for (int y = 0; y < h; ++y) {
        for (int x = 0; x < w; ++x) {
            unsigned long pixel = XGetPixel(strip, x, y);
            meter->backdrop[(top + y) * span + left + x] =
                (from_mask(pixel, strip->red_mask) << 16) |
                (from_mask(pixel, strip->green_mask) << 8) | from_mask(pixel, strip->blue_mask);
        }
    }
    XDestroyImage(strip);
    return 1;
}

static const uint32_t *backdrop(Meter *meter) {
    if (!meter->can_capture) return NULL;
    XWindowAttributes screen;
    if (!XGetWindowAttributes(meter->display, meter->root, &screen) ||
        meter->x < rim || meter->y < rim || meter->x + width + rim > screen.width ||
        meter->y + height + rim > screen.height) return NULL;
    return capture_strip(meter, 0, 0, span, rim) &&
           capture_strip(meter, 0, height + rim, span, rim) &&
           capture_strip(meter, 0, rim, rim, height) &&
           capture_strip(meter, width + rim, rim, rim, height) ? meter->backdrop : NULL;
}

static void draw(Meter *meter) {
    Display *display = meter->display;
    Window ignored;
    XTranslateCoordinates(display, meter->window, meter->root, 0, 0, &meter->x, &meter->y, &ignored);
    const uint32_t *samples = backdrop(meter);
    uint32_t tint = meter->dark ? 0x121627u : 0xeef7f9u;
    float light = (float)sin(meter->x * 0.006 + meter->y * 0.004) * 0.5f;
    for (int y = 0; y < height; ++y) {
        for (int x = 0; x < width; ++x) {
            uint32_t pixel = tn_liquid_pixel(x, y, width, height, height / 2, rim,
                                             meter->dark ? 145 : 160, tint, tint, samples, light);
            if (!meter->alpha)
                pixel = (pixel & 0xffffffu) + tn_liquid_mix(0, tint, 255 - (pixel >> 24));
            XPutPixel(meter->frame, x, y, native_pixel(meter, pixel));
        }
    }
    XPutImage(display, meter->window, meter->gc, meter->frame, 0, 0, 0, 0, width, height);
    for (int lane = 0; lane < 2; ++lane) {
        int x = 12 + lane * 72;
        int point = lane ? 19 : 10, tail = 29 - point, shoulder = lane ? 15 : 14;
        uint32_t accent = lane ? (meter->dark ? 0xff8aefd6 : 0xff126354)
                               : (meter->dark ? 0xffc5d8ff : 0xff28417b);
        XSetForeground(display, meter->gc, native_pixel(meter, accent));
        XDrawLine(display, meter->window, meter->gc, x, point, x, tail);
        XDrawLine(display, meter->window, meter->gc, x - 4, shoulder, x, point);
        XDrawLine(display, meter->window, meter->gc, x + 4, shoulder, x, point);
        const char *rate = lane ? meter->down : meter->up;
        XSetForeground(display, meter->gc, native_pixel(meter, meter->dark ? 0xfff8fbff : 0xff12273d));
        XDrawString(display, meter->window, meter->gc, x + 9,
                    (height + meter->font->ascent - meter->font->descent) / 2,
                    rate, (int)strlen(rate));
    }
    XFlush(display);
}

static Atom atom(Display *display, const char *name) { return XInternAtom(display, name, False); }

static void window_hints(Meter *meter) {
    Display *display = meter->display;
    Window window = meter->window;
    unsigned long hints[] = {2, 0, 0, 0, 0};
    Atom motif = atom(display, "_MOTIF_WM_HINTS");
    XChangeProperty(display, window, motif, motif, 32, PropModeReplace, (unsigned char *)hints, 5);
    Atom states[] = {atom(display, "_NET_WM_STATE_ABOVE"), atom(display, "_NET_WM_STATE_SKIP_TASKBAR"),
                     atom(display, "_NET_WM_STATE_SKIP_PAGER")};
    XChangeProperty(display, window, atom(display, "_NET_WM_STATE"), XA_ATOM, 32,
                    PropModeReplace, (unsigned char *)states, 3);
    XSizeHints size = {.flags = PMinSize | PMaxSize | USPosition, .x = meter->x, .y = meter->y,
                       .min_width = width, .max_width = width, .min_height = height, .max_height = height};
    XSetWMNormalHints(display, window, &size);
    XClassHint class_hint = {"tezznative-network-meter", "TezzNativeNetworkMeter"};
    XSetClassHint(display, window, &class_hint);
    XStoreName(display, window, "Network Meter");
    meter->close = atom(display, "WM_DELETE_WINDOW");
    XSetWMProtocols(display, window, &meter->close, 1);
    int base, error;
    if (!XShapeQueryExtension(display, &base, &error)) return;
    Pixmap mask = XCreatePixmap(display, window, width, height, 1);
    GC gc = XCreateGC(display, mask, 0, NULL);
    XSetForeground(display, gc, 0);
    XFillRectangle(display, mask, gc, 0, 0, width, height);
    XSetForeground(display, gc, 1);
    XFillArc(display, mask, gc, 0, 0, height, height, 0, 360 * 64);
    XFillArc(display, mask, gc, width - height, 0, height, height, 0, 360 * 64);
    XFillRectangle(display, mask, gc, height / 2, 0, width - height, height);
    XShapeCombineMask(display, window, ShapeBounding, 0, 0, mask, ShapeSet);
    XFreeGC(display, gc);
    XFreePixmap(display, mask);
}

static int open_overlay(Meter *meter) {
    Display *display = XOpenDisplay(NULL);
    if (!display) return 0;
    meter->display = display;
    int screen = DefaultScreen(display);
    meter->root = RootWindow(display, screen);
    meter->x = DisplayWidth(display, screen) - width - 16;
    if (meter->x < 0) meter->x = 0;
    meter->y = 24;
    char compositor[40];
    snprintf(compositor, sizeof(compositor), "_NET_WM_CM_S%d", screen);
    Visual *visual = DefaultVisual(display, screen);
    int depth = DefaultDepth(display, screen);
    XVisualInfo info;
    if (XGetSelectionOwner(display, atom(display, compositor)) != None &&
        XMatchVisualInfo(display, screen, 32, TrueColor, &info)) {
        const XRenderPictFormat *format = XRenderFindVisualFormat(display, info.visual);
        if (format && format->type == PictTypeDirect && format->direct.alpha == 24 &&
            format->direct.alphaMask == 255) {
            meter->alpha = 1;
            visual = info.visual;
            depth = info.depth;
        }
    }
    const char *session = getenv("XDG_SESSION_TYPE");
    meter->can_capture = session ? strcmp(session, "wayland") != 0 : !getenv("WAYLAND_DISPLAY");
    meter->colormap = XCreateColormap(display, meter->root, visual, AllocNone);
    XSetWindowAttributes attributes = {
        .colormap = meter->colormap, .border_pixel = 0, .background_pixel = 0,
        .event_mask = ExposureMask | StructureNotifyMask | ButtonPressMask | ButtonReleaseMask |
                      ButtonMotionMask | KeyPressMask
    };
    meter->window = XCreateWindow(display, meter->root, meter->x, meter->y, width, height, 0, depth,
                                  InputOutput, visual, CWColormap | CWBorderPixel | CWBackPixel | CWEventMask,
                                  &attributes);
    meter->frame = XCreateImage(display, visual, depth, ZPixmap, 0, NULL, width, height, 32, 0);
    if (!meter->frame) return 0;
    meter->frame->data = calloc(height, (size_t)meter->frame->bytes_per_line);
    if (!meter->frame->data) return 0;
    meter->gc = XCreateGC(display, meter->window, 0, NULL);
    meter->font = XLoadQueryFont(display, "-misc-fixed-bold-r-normal--13-*-*-*-*-*-iso8859-1");
    if (!meter->font) meter->font = XLoadQueryFont(display, "fixed");
    if (!meter->font) return 0;
    XSetFont(display, meter->gc, meter->font->fid);
    window_hints(meter);
    XMapRaised(display, meter->window);
    return 1;
}

static void close_overlay(Meter *meter) {
    if (!meter->display) return;
    if (meter->font) XFreeFont(meter->display, meter->font);
    if (meter->gc) XFreeGC(meter->display, meter->gc);
    if (meter->frame) XDestroyImage(meter->frame);
    if (meter->window) XDestroyWindow(meter->display, meter->window);
    if (meter->colormap) XFreeColormap(meter->display, meter->colormap);
    XCloseDisplay(meter->display);
}

static int dispatch(Meter *meter, XEvent *event) {
    switch (event->type) {
        case Expose:
        case ConfigureNotify:
            return 1;
        case ButtonPress:
            if (event->xbutton.button == Button3) meter->running = 0;
            if (event->xbutton.button == Button1) {
                meter->drag_x = event->xbutton.x;
                meter->drag_y = event->xbutton.y;
                meter->dragging = 1;
            }
            break;
        case ButtonRelease:
            if (event->xbutton.button == Button1) meter->dragging = 0;
            break;
        case MotionNotify:
            if (meter->dragging)
                XMoveWindow(meter->display, meter->window, event->xmotion.x_root - meter->drag_x,
                            event->xmotion.y_root - meter->drag_y);
            break;
        case KeyPress:
            if (XLookupKeysym(&event->xkey, 0) == XK_Escape) meter->running = 0;
            break;
        case ClientMessage:
            if ((Atom)event->xclient.data.l[0] == meter->close) meter->running = 0;
            break;
        case DestroyNotify:
            meter->window = None;
            meter->running = 0;
            break;
    }
    return 0;
}

int main(void) {
    Meter meter = {.running = 1, .up = "-", .down = "-"};
    if (!open_overlay(&meter)) {
        close_overlay(&meter);
        fputs("Network Meter needs an X11 display and a core X11 font.\n", stderr);
        return 1;
    }
    uint64_t next_sample = 0, next_frame = 0, previous_time = 0;
    Counters previous = {0};
    struct pollfd input = {ConnectionNumber(meter.display), POLLIN, 0};
    while (meter.running) {
        int redraw = 0;
        while (meter.running && XPending(meter.display)) {
            XEvent event;
            XNextEvent(meter.display, &event);
            redraw |= dispatch(&meter, &event);
        }
        if (!meter.running) break;
        uint64_t now = milliseconds();
        if (now >= next_sample) {
            Counters current = sample();
            uint64_t elapsed = now - previous_time;
            if (current.index && current.index == previous.index && elapsed && elapsed < 3000 &&
                current.rx >= previous.rx && current.tx >= previous.tx) {
                format_rate(meter.up, current.tx - previous.tx, elapsed);
                format_rate(meter.down, current.rx - previous.rx, elapsed);
            } else {
                strcpy(meter.up, "-");
                strcpy(meter.down, "-");
            }
            previous = current;
            previous_time = now;
            meter.dark = dark_preference();
            next_sample = now + 1000;
            redraw = 1;
        }
        if (redraw || now >= next_frame) {
            draw(&meter);
            next_frame = now + (meter.can_capture ? 200 : 1000);
        }
        uint64_t wake = next_frame < next_sample ? next_frame : next_sample;
        now = milliseconds();
        if (poll(&input, 1, now < wake ? (int)(wake - now) : 0) < 0 && errno != EINTR) break;
        if (input.revents & (POLLERR | POLLHUP | POLLNVAL)) break;
    }
    close_overlay(&meter);
    return 0;
}
