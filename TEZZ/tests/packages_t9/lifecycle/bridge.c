/* Hosted package bridge. The VFS, verifier, policy, installer and service
 * supervisor are real. Use the N8 RAM device and deterministic task events.
 * Its synthetic test_verify function is never bound to the signed store. */
#include <assert.h>
#include "test_tezx_n8_supervisor.c"
#include "tezx_image.h"

#define ABI
#define TEZZ_N7_PACKAGES 1
enum { GUI_SLICES = 12, NATIVE_BUDGET = 4 };
typedef struct {
    const uint8_t *start, *end;
    const char *id;
    const uint32_t *version;
    unsigned role, rights;
    const char *url;
} NativeFixture;
typedef struct {
    struct { unsigned window; } native;
    I handle, pid;
} Task;

static Task gui, job;
static int busy, ready = 1;
static I uid, devices, last_status, checked, admitted[3];
static const char *const names[] = {"local.calculator", "local.reminder", "local.textfind"};
static int tezz_smp_current(void) { return 0; }
static I proc__uid(void) { return uid; }
static int proc__can_device(void) { return devices != 0; }
static int tezz_ui_session_mode(void) { return 0; }
static void native_u64(uint8_t *p, uint64_t v) {
    for (int i = 0; i < 8; ++i) p[i] = (uint8_t)(v >> (8*i));
}

/* The handoff ends at verified executable bytes. No untrusted code runs on
 * the host. The N8 task shim takes over only for service supervision. */
static Task *native_start(NativeFixture file, int budget) {
    TzxImage plan;
    assert(uid == 1000 && budget == GUI_SLICES);
    assert(tzx_validate(file.start, (size_t)(file.end-file.start), &plan) == NULL);
    assert(file.version[0] == 1 && file.version[1] == 0 && file.version[2] <= 1);
    int i = 0;
    while (i < 3 && strcmp(file.id, names[i])) ++i;
    assert(i < 3 && file.role == (i == 1 ? 2u : 1u));
    assert(file.rights == (i == 1 ? 65u : 32u) && file.url && !file.url[0]);
    ++admitted[i];
    ++launches;
    job = (Task){.handle = 40 + launches, .pid = 140 + launches};
    return &job;
}

#include "tezx_package.h"

I package_bridge(I op, I data, I bytes, I metadata, I owner, I device_right) {
    uid = owner;
    devices = device_right;
    I rc = tezz_native_package(op, (const uint8_t *)data, bytes, (uint8_t *)metadata);
    if (op == 0) ++checked;
    if (op == 1 && rc > 0) {
        assert(rc == job.handle);
        if (job.native.window) {
            assert(gui.handle == job.handle && gui.pid == job.pid);
            gui = (Task){0};  /* simulate closing the window after admission */
        }
    }
    return last_status = rc;
}

I bridge_result(void) { return last_status; }

I read_fixture(I index, I upgrade, I dst, I capacity, I corrupt) {
    assert(index >= 0 && index < 3 && (upgrade == 0 || upgrade == 1));
    char source[64];
    snprintf(source, sizeof source, "%s%s.tez", names[index], upgrade ? ".upgrade" : "");
    FILE *file = fopen(source, "rb");
    assert(file && dst && capacity > 0);
    uint8_t *p = (uint8_t *)dst;
    size_t bytes = fread(p, 1, (size_t)capacity, file);
    assert(bytes >= 204 && !ferror(file) && fgetc(file) == EOF && !fclose(file));
    size_t code_end = 48 + (size_t)tzx_u32(p+16) + tzx_u32(p+20);
    assert(code_end > 48 && code_end <= bytes-64);
    if (corrupt == 1) p[code_end-1] ^= 1;
    if (corrupt == 2) {
        assert(code_end < bytes-64);
        p[code_end] ^= 1;
    }
    return (I)bytes;
}

I report_fixture(void) {
    assert(!pid && !gui.handle && checked > 0);
    assert(admitted[0] && admitted[1] && admitted[2]);
    printf("T9 checks=%lld calculator=%lld reminder=%lld textfind=%lld\n",
           (long long)checked, (long long)admitted[0], (long long)admitted[1],
           (long long)admitted[2]);
    return 0;
}
