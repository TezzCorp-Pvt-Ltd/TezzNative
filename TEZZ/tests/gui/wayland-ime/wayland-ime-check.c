#include "host_gui_backend.h"
#include "host_gui_utf8.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

#define CHECK(check) do { if (!(check)) { fprintf(stderr,"line %d: %s\n",__LINE__,#check); return 1; } } while (0)

typedef struct {
    unsigned int serial, hint, purpose, cause;
    int active, sent, cursor, anchor;
    size_t length;
    char text[4001];
} Report;

static struct sockaddr_un address;
static char report_path[192];
static int fd, changed;

static void pump(void){
    for (int i = 0; i < 5; ++i){
        tn_host_fb_wait_events_ms(18);
        tn_host_fb_pump_events();
        long long fields[GUI_EVENT_FIELD_COUNT];
        while (tn_host_fb_poll_event(fields,GUI_EVENT_FIELD_COUNT) == 1)
            if (fields[0] == GUI_EDIT && fields[1] == GUI_EDIT_CHANGED) ++changed;
    }
}

static Report read_report(void){
    Report last = {0};
    FILE *file = fopen(report_path,"r");
    if (!file) return last;
    char line[8192];
    while (fgets(line,sizeof(line),file)){
        Report current = {0};
        int start = 0;
        if (sscanf(line,"%u %d %d %u %u %u %d %d %zu %n",&current.serial,&current.active,&current.sent,
                &current.hint,&current.purpose,&current.cause,&current.cursor,&current.anchor,&current.length,&start) != 9 ||
            !start || current.length > 4000) continue;
        for (size_t i = 0; i < current.length; ++i){
            char pair[] = {line[start+i*2],line[start+i*2+1],0};
            current.text[i] = (char)strtol(pair,NULL,16);
        }
        last = current;
    }
    fclose(file);
    return last;
}

static void send_batch(const char *packet){
    size_t length = strlen(packet);
    if (sendto(fd,packet,length,0,(struct sockaddr *)&address,sizeof(address)) != (ssize_t)length){ perror("IME injection"); exit(2); }
    pump();
}

static int text_is(long long edit, const char *expected){
    char buffer[7000];
    return tn_host_fb_edit_get_text(edit,buffer,sizeof(buffer)) >= 0 && !strcmp(buffer,expected);
}

int main(void){
    const char *runtime = getenv("XDG_RUNTIME_DIR");
    CHECK(runtime);
    fd = socket(AF_UNIX,SOCK_DGRAM,0);
    CHECK(fd >= 0);
    address.sun_family = AF_UNIX;
    CHECK(snprintf(address.sun_path,sizeof(address.sun_path),"%s/ime-inject",runtime) < (int)sizeof(address.sun_path));
    CHECK(snprintf(report_path,sizeof(report_path),"%s/ime-report",runtime) < (int)sizeof(report_path));
    CHECK(tn_host_fb_init_ex("Wayland IME surrounding test",640,440) == 0);
    long long edit = tn_host_fb_edit_add(20,20,570,170,GUI_EDIT_MULTILINE|GUI_EDIT_RICH,8000);
    long long password = tn_host_fb_edit_add(20,210,260,45,GUI_EDIT_PASSWORD,80);
    long long readonly = tn_host_fb_edit_add(20,280,260,45,GUI_EDIT_READONLY,80);
    CHECK(edit > 0 && password > 0 && readonly > 0 && tn_host_fb_edit_focus(edit) == 0);
    const char original[] = "X\xc3\xa9\xf0\x9f\x99\x82\xe6\xbc\xa2Y";
    CHECK(tn_host_fb_edit_set_text(edit,original) == 0);
    CHECK(tn_host_fb_edit_select(edit,2,4) == 0);
    CHECK(tn_host_fb_edit_format(edit,GUI_RICH_BOLD,GUI_RICH_BOLD,-1,0) == 0);
    CHECK(tn_host_fb_present() == 0);
    pump();
    usleep(150000);
    pump();
    Report state = read_report();
    CHECK(state.active && state.sent && state.cursor == 7 && state.anchor == 3 && !strcmp(state.text,original));

    int changes = changed;
    send_batch("0 1 0 626164 - 0 0");
    CHECK(text_is(edit,original) && changed == changes);
    send_batch("0 2 3 6f6b - 0 0");
    CHECK(text_is(edit,"XokY") && changed == changes+1);
    state = read_report();
    CHECK(state.sent && state.cause == 0 && state.cursor == 3 && state.anchor == 3 && !strcmp(state.text,"XokY"));
    CHECK(tn_host_fb_edit_history(edit,2) == 1 && text_is(edit,original));
    pump();
    state = read_report();
    CHECK(state.sent && state.cause == 1 && state.cursor == 7 && state.anchor == 3);
    send_batch("0 2 3 - - 0 0");
    CHECK(text_is(edit,"X\xf0\x9f\x99\x82Y"));
    long long selection[2], style[4];
    CHECK(tn_host_fb_edit_selection(edit,selection,2) == 0 && selection[0] == 1 && selection[1] == 3);
    CHECK(tn_host_fb_edit_format_get(edit,style,4) == 0 && style[0] == GUI_RICH_BOLD);
    state = read_report();
    CHECK(state.sent && state.anchor == 1 && state.cursor == 5);
    send_batch("0 0 0 - c3a9 2 2");
    CHECK(text_is(edit,"XY"));
    state = read_report();
    CHECK(!strcmp(state.text,"XY") && state.anchor == 1 && state.cursor == 1);
    send_batch("0 0 0 f09f9982 - 0 0");
    CHECK(text_is(edit,"X\xf0\x9f\x99\x82Y"));
    puts("PASS UTF-8 snapshots, IME causes, atomic Unicode replacement, undo, rich selection and preedit exclusion");

    unsigned int old_serial = read_report().serial;
    CHECK(tn_host_fb_edit_select(edit,0,0) == 0);
    pump();
    CHECK(read_report().serial > old_serial);
    char packet[100];
    snprintf(packet,sizeof(packet),"%u 4 0 626164 - 0 0",old_serial);
    send_batch(packet);
    CHECK(text_is(edit,"X\xf0\x9f\x99\x82Y"));
    send_batch("0 0 0 - - 0 0");
    state = read_report();
    snprintf(packet,sizeof(packet),"%u 0 0 626164 - 0 0",state.serial+1);
    send_batch(packet);
    CHECK(text_is(edit,"X\xf0\x9f\x99\x82Y"));
    snprintf(packet,sizeof(packet),"%u 0 0 2b - 0 0",old_serial);
    send_batch(packet);
    CHECK(text_is(edit,"+X\xf0\x9f\x99\x82Y") && read_report().serial == state.serial);
    send_batch("0 0 0 - - 0 0");
    CHECK(read_report().serial > state.serial && read_report().cause == 0);
    char large[6001];
    for (int i = 0; i < 6000; i += 3) memcpy(large+i,"\xe2\x82\xac",3);
    large[6000] = '\0';
    CHECK(tn_host_fb_edit_set_text(edit,large) == 0 && tn_host_fb_edit_select(edit,1000,1003) == 0);
    pump();
    state = read_report();
    CHECK(state.sent && state.length <= 4000 && state.length >= 3900 && state.cursor-state.anchor == 9);
    CHECK(tn_gui_utf8_valid(state.text,state.length));
    CHECK(tn_host_fb_edit_select(edit,0,-1) == 0);
    pump();
    state = read_report();
    CHECK(state.active && !state.sent && state.length == 0);
    CHECK(tn_host_fb_edit_select(edit,1000,1000) == 0);
    pump();
    CHECK(read_report().sent);
    puts("PASS bounded UTF-8 snapshots, oversized selections and stale deletion protection");

    old_serial = read_report().serial;
    CHECK(tn_host_fb_edit_set_text(password,"hidden-private-value") == 0);
    CHECK(tn_host_fb_edit_select(password,6,6) == 0 && tn_host_fb_edit_focus(password) == 0);
    pump();
    state = read_report();
    CHECK(state.serial > old_serial && state.active && state.purpose && state.hint && !state.sent && !state.length);
    snprintf(packet,sizeof(packet),"%u 0 0 626164 - 0 0",old_serial);
    send_batch(packet);
    send_batch("0 1 0 626164 - 0 0");
    CHECK(text_is(password,"hidden-private-value") && !read_report().length);
    send_batch("0 0 0 21 - 0 0");
    CHECK(text_is(password,"hidden!-private-value") && !read_report().length);
    CHECK(tn_host_fb_edit_focus(readonly) == 0);
    pump();
    CHECK(!read_report().active && !read_report().sent);
    CHECK(tn_host_fb_close() == 0);
    close(fd);
    puts("PASS password privacy, focus handoff and read-only IME disable");
    return 0;
}
