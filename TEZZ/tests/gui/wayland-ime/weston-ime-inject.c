#include <libweston/libweston.h>
#include <wayland-server-protocol.h>
#include "text-input-v3-server.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

void weston_seat_init(struct weston_seat *, struct weston_compositor *, const char *);
void weston_seat_release(struct weston_seat *);

static struct weston_seat seat;
static struct wl_resource *input, *surface;
static struct wl_protocol_logger *logger;
static struct wl_event_source *source;
static struct wl_listener compositor_destroy;
static struct sockaddr_un address;
static uint32_t serial, hint, purpose, cause;
static int active, cursor, anchor, sent;
static char surrounding[4001];
static FILE *report;
static int fd;

static void destroy(struct wl_client *client, struct wl_resource *resource){
    (void)client; wl_resource_destroy(resource);
}

static void reset(struct wl_client *client, struct wl_resource *resource){
    (void)client; (void)resource;
    active = 1;
    surrounding[0] = '\0';
    cursor = anchor = sent = 0;
    hint = purpose = cause = 0;
}

static void disable(struct wl_client *client, struct wl_resource *resource){ reset(client,resource); active = 0; }

static void set_surrounding(struct wl_client *client, struct wl_resource *resource, const char *text, int32_t c, int32_t a){
    (void)client; (void)resource;
    if (strlen(text) > 4000) abort();
    strcpy(surrounding,text);
    cursor = c; anchor = a; sent = 1;
}

static void set_cause(struct wl_client *client, struct wl_resource *resource, uint32_t why){
    (void)client; (void)resource; cause = why;
}

static void content(struct wl_client *client, struct wl_resource *resource, uint32_t h, uint32_t p){
    (void)client; (void)resource; hint = h; purpose = p;
}

static void rectangle(struct wl_client *client, struct wl_resource *resource, int32_t x, int32_t y, int32_t w, int32_t h){
    (void)client; (void)resource; (void)x; (void)y; (void)w; (void)h;
}

static void commit(struct wl_client *client, struct wl_resource *resource){
    (void)client; (void)resource;
    fprintf(report,"%u %d %d %u %u %u %d %d %zu ",++serial,active,sent,hint,purpose,cause,cursor,anchor,strlen(surrounding));
    for (const unsigned char *c = (const unsigned char *)surrounding; *c; ++c) fprintf(report,"%02x",*c);
    fputc('\n',report);
    fflush(report);
    sent = 0;
    cause = 0;
}

static const struct zwp_text_input_v3_interface text_ops = {
    .destroy=destroy,.enable=reset,.disable=disable,.set_surrounding_text=set_surrounding,
    .set_text_change_cause=set_cause,.set_content_type=content,.set_cursor_rectangle=rectangle,.commit=commit,
};

static void input_gone(struct wl_resource *res){ if (res == input) { input = NULL; surface = NULL; } }

static void get_input(struct wl_client *client, struct wl_resource *manager, uint32_t id, struct wl_resource *seat_resource){
    (void)manager; (void)seat_resource;
    input = wl_resource_create(client,&zwp_text_input_v3_interface,1,id);
    if (!input) { wl_client_post_no_memory(client); return; }
    serial = 0;
    wl_resource_set_implementation(input,&text_ops,NULL,input_gone);
}

static const struct zwp_text_input_manager_v3_interface manager_ops = {.destroy=destroy,.get_text_input=get_input};

static void bind_manager(struct wl_client *client, void *data, uint32_t version, uint32_t id){
    (void)data; (void)version;
    struct wl_resource *resource = wl_resource_create(client,&zwp_text_input_manager_v3_interface,1,id);
    if (!resource) { wl_client_post_no_memory(client); return; }
    wl_resource_set_implementation(resource,&manager_ops,NULL,NULL);
}

static void on_protocol(void *data, enum wl_protocol_logger_type type, const struct wl_protocol_logger_message *message){
    (void)data;
    if (type != WL_PROTOCOL_LOGGER_REQUEST || !input || surface ||
        wl_resource_get_client(message->resource) != wl_resource_get_client(input) ||
        strcmp(wl_resource_get_class(message->resource),"wl_surface") || strcmp(message->message->name,"commit")) return;
    surface = message->resource;
    zwp_text_input_v3_send_enter(input,surface);
}

static void unhex(char *text){
    size_t count = strlen(text)/2;
    for (size_t i = 0; i < count; ++i){
        char pair[] = {text[i*2],text[i*2+1],0};
        text[i] = (char)strtol(pair,NULL,16);
    }
    text[count] = '\0';
}

static int receive(int sock, uint32_t mask, void *data){
    (void)mask; (void)data;
    char msg[4096];
    ssize_t size = recv(sock,msg,sizeof(msg)-1,0);
    if (size <= 0 || !input) return 0;
    msg[size] = '\0';
    unsigned int done, before, after;
    int begin, end;
    char inserted[1025], preview[1025];
    if (sscanf(msg,"%u %u %u %1024s %1024s %d %d",&done,&before,&after,inserted,preview,&begin,&end) != 7) return 0;
    if (before || after) zwp_text_input_v3_send_delete_surrounding_text(input,before,after);
    if (strcmp(inserted,"-")) { unhex(inserted); zwp_text_input_v3_send_commit_string(input,inserted); }
    if (strcmp(preview,"-")) { unhex(preview); zwp_text_input_v3_send_preedit_string(input,preview,begin,end); }
    zwp_text_input_v3_send_done(input,done ? done : serial);
    return 0;
}

static void close_module(struct wl_listener *listener, void *data){
    (void)data;
    wl_list_remove(&listener->link);
    wl_event_source_remove(source);
    wl_protocol_logger_destroy(logger);
    weston_seat_release(&seat);
    close(fd);
    unlink(address.sun_path);
    fclose(report);
}

WL_EXPORT int wet_module_init(struct weston_compositor *compositor, int *argc, char *argv[]){
    (void)argc; (void)argv;
    const char *runtime = getenv("XDG_RUNTIME_DIR");
    if (!runtime) return -1;
    address.sun_family = AF_UNIX;
    int n = snprintf(address.sun_path,sizeof(address.sun_path),"%s/ime-inject",runtime);
    if (n < 0 || (size_t)n >= sizeof(address.sun_path)) return -1;
    char path[200];
    snprintf(path,sizeof(path),"%s/ime-report",runtime);
    report = fopen(path,"w");
    fd = socket(AF_UNIX,SOCK_DGRAM|SOCK_NONBLOCK|SOCK_CLOEXEC,0);
    if (!report || fd < 0 || bind(fd,(struct sockaddr *)&address,sizeof(address))) return -1;
    weston_seat_init(&seat,compositor,"TezzNative IME test seat");
    if (!wl_global_create(compositor->wl_display,&zwp_text_input_manager_v3_interface,1,NULL,bind_manager)) return -1;
    logger = wl_display_add_protocol_logger(compositor->wl_display,on_protocol,NULL);
    source = wl_event_loop_add_fd(wl_display_get_event_loop(compositor->wl_display),fd,WL_EVENT_READABLE,receive,NULL);
    if (!logger || !source) return -1;
    return weston_compositor_add_destroy_listener_once(compositor,&compositor_destroy,close_module) ? 0 : -1;
}
