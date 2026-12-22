/* Host model of the TEZX loader. The extracted functions come directly
 * from the kernel worktree. No page tables are installed and no bytes
 * from a fixture are ever executed. */
#include <assert.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define TEZZ_N4_TEST 1
#include "worker.h"
#include "task_context.h"
#include "d3_types.h"
#include "layout.h"

_Static_assert(PAGE == 4096 && NATIVE_STACK * PAGE == 65536, "64 KiB user stack");
_Static_assert(STACK_STRIDE == NATIVE_STACK + 1, "one guard per user stack");

enum { ROOT = 32 * 1024 * 1024, MAX_PAGES = 4200 };
static uint64_t kernel[512], aliases[MAX_PAGES];
static uint8_t *memory;
static int busy, submitted;

/* Simulate the physical allocator, direct-map leaves and task admission.
 * Seed the pages with nonzero bytes so the loader must perform its wipe. */
static int64_t pmem__alloc_pages(int64_t pages) {
    assert(!memory && pages > 0 && pages <= MAX_PAGES);
    memory = malloc((size_t)pages * PAGE);
    assert(memory);
    memset(memory, 0xa5, (size_t)pages * PAGE);
    for (int i = 0; i < pages; ++i)
        aliases[i] = (ROOT + i * PAGE) | 3;
    return ROOT;
}

static uintptr_t tezz_page_root(void) { return PAGE; }
static void *vmem__phys_to_virt(uintptr_t root) {
    if (root == PAGE) return kernel;
    assert(root == ROOT && memory);
    return memory;
}
static uint64_t *native_direct_leaf(uint64_t phys) {
    assert(phys >= ROOT && phys < ROOT + MAX_PAGES * PAGE && !(phys % PAGE));
    return aliases + (phys - ROOT) / PAGE;
}
static void native_direct_set(uint64_t *leaf, uint64_t phys, uint64_t flags) {
    *leaf = phys | flags;
}
static int native_protection(void) { return 1; }
static int tezz_smp_current(void) { return 0; }
static int proc__uid(void) { return 1000; }
static int proc__pid(void) { return 2; }
static int proc__session(void) { return 1; }
static int proc__worker(void) { return 7; }
static int pit__uptime_ms(void) { return 1; }
static int scheduler__submit(int64_t pid, int qos, int budget) {
    assert(pid == 7 && qos == 2 && budget == NATIVE_BUDGET);
    return ++submitted;
}
static void release(Task *t) { (void)t; abort(); }

#include "mapping.h"

static void check_stacks(Task *t) {
    uint64_t *pte = native_leaves(t);
    assert(native_permissions(t));
    assert(t->pages == (int)(t->native.image.span / PAGE) + 1 + 2 * STACK_STRIDE);
    assert(t->nthreads == 2 && submitted == 2);
    for (int i = 0; i < 2; ++i) {
        int top = t->pages - (1 - i) * STACK_STRIDE;
        assert(t->cpu[i].rsp == USER_BASE + top * PAGE);
        assert(!pte[top - STACK_STRIDE]);
        for (int page = top - NATIVE_STACK; page < top; ++page) {
            assert(pte[page] == (native_phys(t, page) | TZX_NX | 7));
            for (int j = 0; j < PAGE; ++j)
                assert(t->mem[page * PAGE + j] == 0);
        }
    }
}

static void check_image(Task *t, const TzxImage *plan, const uint8_t *data) {
    const uint64_t *pte = native_leaves(t);
    unsigned page = 0;
    for (unsigned i = 0; i < plan->count; ++i) {
        const TzxSegment *s = &plan->segments[i];
        const uint8_t *mapped = t->mem + s->rva;
        assert(!memcmp(mapped, data + s->offset, s->bytes));
        for (unsigned k = s->bytes; k < s->memory; ++k) assert(!mapped[k]);
        while (page < s->rva / PAGE) {
            assert(!pte[page]);
            ++page;
        }
        const uint64_t flags = 5 | (s->flags & 2) | ((s->flags & 4) ? 0 : TZX_NX);
        while (page * PAGE < s->rva + s->memory) {
            assert(pte[page] == (native_phys(t, page) | flags));
            ++page;
        }
    }
    assert(page == plan->span / PAGE);
}

int main(int argc, char **argv) {
    static uint8_t data[8 * 1024 * 1024 + 1];
    assert(argc == 2);
    FILE *f = fopen(argv[1], "rb");
    assert(f);
    size_t n = fread(data, 1, sizeof data, f);
    assert(!ferror(f) && fgetc(f) == EOF);
    fclose(f);
    TzxImage plan;
    const char *error = tzx_validate(data, n, &plan);
    Task *task = native_start((NativeFixture){data, data + n}, NATIVE_BUDGET);
    if (error) {
        assert(!task && !memory && !submitted);
        puts(error);
        return 0;
    }
    assert(task && task->cpu[0].rip == USER_BASE + plan.entry);
    assert(native_permissions(task));
    check_image(task, &plan, data);
    /* A reused child stack must be clean even if it had prior data. */
    memset(task->mem + (task->pages - NATIVE_STACK) * PAGE, 0xa5, NATIVE_STACK * PAGE);
    assert(native_create(task, USER_BASE + plan.entry, 41) > 0);
    assert(task->cpu[1].rdi == 41);
    check_stacks(task);
    printf("OK %u %u %u\n", plan.count, plan.span, plan.entry);
    for (unsigned i = 0; i < plan.count; ++i) {
        TzxSegment *s = &plan.segments[i];
        printf("%u %u %u %u %u\n", s->offset, s->bytes, s->rva, s->memory, s->flags);
    }
    free(memory);
    return 0;
}
