/* QEMU's direct -kernel Multiboot 1 loader enters 32-bit protected mode.
 * Translate to the empty Multiboot 2 information list used by the PC test.
 * This is a fixture only. The normal firmware workflow boots through GRUB. */
  .section .multiboot2,"a"
  .balign 4
  .long 0x1badb002, 0, -0x1badb002
  .balign 8
.Linfo:
  .long 16, 0
  .long 0, 8
  .section .text.boot,"ax"
  .code32
  .global t8_entry
t8_entry:
  cmpl $0x2badb002, %eax
  jne .Lbad
  movl $0x36d76289, %eax
  movl $.Linfo, %ebx
  jmp _start
.Lbad:
  cli
  hlt
  jmp .Lbad
  .section .note.GNU-stack,"",@progbits
