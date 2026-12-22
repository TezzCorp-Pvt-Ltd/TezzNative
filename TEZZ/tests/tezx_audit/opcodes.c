// Exercise the TEZX dispatcher directly so a rejected source signature
// cannot hide an omitted opcode. These images are inspected, never executed.
#include "ir_codegen_tezx.h"
#include "util.h"
#include <stdlib.h>

void die(const char *reason) {
  fprintf(stderr, "%s\n", reason);
  abort();
}

static int probe(const char *name, IRIns target, int expected) {
  Type integer = {.k=TY_I64};
  Type fp = {.k=TY_FN, .fret=&integer};
  if (target.op == I_CALLPTR) target.call_ty = &fp;
  IRIns body[] = {
    {.op=I_ICONST, .a=0, .imm=42},
    {.op=I_ADDRSYM, .a=1, .name="leaf", .nlen=4},
    {.op=I_ALLOCA, .a=2, .size=8, .align=8},
    {.op=I_STORE, .a=2, .b=0, .size=8},
    target,
    {.op=I_LABEL, .a=0},
    {.op=I_RET, .a=0}
  };
  IRIns leaf[] = {{.op=I_ICONST, .imm=42}, {.op=I_RET}};
  IRString text = {.bytes="hello", .len=5};
  IRFunc functions[] = {
    {.name="main", .len=4, .ins=body, .n=sizeof(body)/sizeof(*body),
     .max_reg=3, .next_label=2, .ret_ty=&integer},
    {.name="leaf", .len=4, .ins=leaf, .n=2, .max_reg=0, .ret_ty=&integer}
  };
  IRModule module = {.tezzos_user=1, .fns=functions, .fn_n=2, .strs=&text, .str_n=1};
  unsigned modes[] = {0, TEZX_OPT_ALL | TEZX_SSE2_TESTED};
  for (int i=0; i<2; ++i) {
    TezxImage img = {0};
    int ok = ir_x64_tezx_lower_opts(&module, &img, modes[i]) == 0;
    int pass = ok == expected && (!ok || (img.text && img.entry < img.text_size));
    free(img.text);
    free(img.rodata);
    free(img.data);
    if (!pass) {
      fprintf(stderr, "unexpected lowering outcome for %s mode %u\n", name, modes[i]);
      return 1;
    }
  }
  printf("%s %s\n", name, expected ? "emitted" : "rejected");
  return 0;
}

int main(void) {
  int failed = 0;
#define EMIT(opcode, ...) failed += probe(#opcode, (IRIns){.op=opcode, __VA_ARGS__}, 1)
#define GAP(opcode) failed += probe(#opcode, (IRIns){.op=opcode, .a=3}, 0)
  EMIT(I_ICONST, .a=3, .imm=42);
  GAP(I_FCONST);
  EMIT(I_ADDRSYM, .a=3, .name="leaf", .nlen=4);
  EMIT(I_SCONST, .a=3, .sid=0);
  EMIT(I_MOV, .a=3, .b=0);
  EMIT(I_BIN, .a=3, .binop=B_ADD);
  EMIT(I_CMP, .a=3, .cmpop=C_GT);
  GAP(I_FBIN);
  GAP(I_FCMP);
  GAP(I_I2F);
  GAP(I_F2I);
  GAP(I_F32_TO_F64);
  GAP(I_F64_TO_F32);
  GAP(I_BF16_TO_F32);
  GAP(I_F32_TO_BF16);
  GAP(I_F16_TO_F32);
  GAP(I_F32_TO_F16);
  GAP(I_F8_TO_F32);
  GAP(I_F32_TO_F8);
  GAP(I_F8_E5M2_TO_F32);
  GAP(I_F32_TO_F8_E5M2);
  EMIT(I_CALL, .a=3, .name="leaf", .nlen=4);
  EMIT(I_CALLPTR, .a=3, .b=1);
  EMIT(I_ALLOCA, .a=3, .size=8, .align=8);
  EMIT(I_LOAD, .a=3, .b=2, .size=8, .load_kind=TY_I64);
  EMIT(I_STORE, .a=2, .b=0, .size=8);
  EMIT(I_GEP, .a=3, .b=2, .imm=1);
  EMIT(I_RET, .a=0);
  EMIT(I_LABEL, .a=1);
  EMIT(I_JMP, .a=0);
  EMIT(I_JZ, .a=0, .b=0);
  EMIT(I_TRAP, .a=0);
  failed += probe("load_f64", (IRIns){.op=I_LOAD, .a=3, .b=2, .size=8, .load_kind=TY_F64}, 0);
  return failed != 0;
}
