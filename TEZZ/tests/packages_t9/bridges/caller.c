/* Independent public ABI and by-value checks for the generated C header. */
#include <assert.h>
#include <inttypes.h>
#include <stddef.h>
#include <stdio.h>
#include "providers.h"

_Static_assert(sizeof(ProviderSession) == 48, "session bytes");
_Static_assert(_Alignof(ProviderSession) == 8, "session alignment");
#define OFFSET(field, value) _Static_assert(offsetof(ProviderSession, field) == value, #field)
OFFSET(services, 0);
OFFSET(extensions, 8);
OFFSET(role, 16);
OFFSET(grants, 24);
OFFSET(stdout_token, 32);
OFFSET(fixed_url, 40);
OFFSET(child, 41);
OFFSET(window_grant, 42);
OFFSET(opened, 43);
OFFSET(focused, 44);
OFFSET(unlocked, 45);
OFFSET(ready, 46);

int main(void) {
    ProviderSession session = {
        .services=65537, .extensions=127, .role=1, .grants=39,
        .stdout_token=INT64_MIN, .fixed_url=true, .window_grant=true,
        .opened=true, .focused=true, .unlocked=true
    };
    assert(validate(session, 1, INT64_MIN, 1, 4096) == 0);
    assert(validate(session, 1, INT64_MIN, 1, 4097) == -5);
    assert(validate(session, 16, INT64_MIN, INT64_MAX, 2) == -2);
    assert(validate(session, 27, 1, 4096, 0) == 0);
    assert(validate(session, 34, 1024, 32, 0) == 0);
    assert(validate(session, 35, 1, 255, 0) == 0);
    session.fixed_url = false;
    session.focused = false;
    assert(preflight(session, 26) == -4 && preflight(session, 35) == -4);
    assert(preflight(session, 38) == 0);
    session.unlocked = false;
    assert(preflight(session, 38) == -4);
    session.window_grant = false;
    assert(preflight(session, 41) == -4);
    session.role = 2;
    assert(preflight(session, 24) == 0 && preflight(session, 39) == -4);
    session.ready = true;
    assert(preflight(session, 39) == -6);
    session.unlocked = true;
    assert(validate(session, 39, 1024, 63, 0) == 0);
    session.child = true;
    assert(preflight(session, 39) == -4 && preflight(session, 8) == 0);
    assert(session.stdout_token == INT64_MIN && session.grants == 39);
    assert(negotiate(-7) == 65536);
    assert(status(12, -7) == 0 && status(40, -7) == -7);
    assert(pending(7, -9) && !pending(7, -10));
    for (int op=0; op<=42; ++op)
        printf("%d %" PRId64 " %" PRId64 " %" PRId64 "\n",
               op, minimum(op), extension(op), rights(op));
    return 0;
}
