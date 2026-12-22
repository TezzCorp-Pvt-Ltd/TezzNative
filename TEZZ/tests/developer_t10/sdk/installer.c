/* Use T9's real kernel verifier, RAM device and supervisor shims. */
#include "bridge.c"

const char *expected_id(void) { return tez_grants[0].id; }

I read_candidate(I dst, I capacity) {
    FILE *key = fopen("authority.bin", "rb");
    if (!key) return -1;
    int i = fgetc(key);
    TezGrant *g = &tez_grants[0];
    int ok = i >= 0 && i < 3 && fread(g->public_key, 1, 65, key) == 65 &&
             fgetc(key) == EOF && !ferror(key);
    fclose(key);
    if (!ok) return -1;
    memcpy(g->id, names[i], strlen(names[i]) + 1);
    g->role = i == 1 ? 2 : 1;
    g->rights = i == 1 ? 65 : 32;
    g->window = i != 1;
    FILE *input = fopen("candidate.tez", "rb");
    if (!input) return -1;
    size_t n = fread((void *)dst, 1, (size_t)capacity, input);
    ok = fgetc(input) == EOF && !ferror(input);
    fclose(input);
    return ok ? (I)n : -1;
}
