/* x64_selftest.c: emits every encoder form of x64_emit.h with the expected objdump (Intel syntax) text, then x64_selftest.py compares the two.
 * usage: x64_selftest <out.bin> <out.exp>   (the .exp file has one expected line per instruction, in order) */
#include <stdio.h>
#include <stdlib.h>
#include "../x64_emit.h"

static uint8_t buf[1 << 16];
static x64_t A = { buf, buf + sizeof buf, 0 };
static FILE *ef;
#define T(exp, stmt) do { stmt; fprintf(ef, "%s\n", exp); } while (0)

int main(int argc, char **argv)
{
    if (argc < 3) return 2;
    ef = fopen(argv[2], "w");
    x64_t *a = &A;
    /* mov */
    T("mov    eax,ecx", x_mov_rr(a, 4, RAX, RCX));
    T("mov    r9d,r14d", x_mov_rr(a, 4, R9, R14));
    T("mov    rax,r15", x_mov_rr(a, 8, RAX, R15));
    T("mov    ax,dx", x_mov_rr(a, 2, RAX, RDX));
    T("mov    sil,dil", x_mov_rr(a, 1, RSI, RDI));
    T("mov    al,cl", x_mov_rr(a, 1, RAX, RCX));
    T("mov    r8b,al", x_mov_rr(a, 1, R8, RAX));
    T("mov    eax,DWORD PTR [rbx+0x20]", x_mov_rm(a, 4, RAX, XM(RBX, 0x20)));
    T("mov    eax,DWORD PTR [rbx]", x_mov_rm(a, 4, RAX, XM(RBX, 0)));
    T("mov    eax,DWORD PTR [rbp+0x0]", x_mov_rm(a, 4, RAX, XM(RBP, 0)));
    T("mov    eax,DWORD PTR [r13+0x0]", x_mov_rm(a, 4, RAX, XM(R13, 0)));
    T("mov    eax,DWORD PTR [rsp]", x_mov_rm(a, 4, RAX, XM(RSP, 0)));
    T("mov    eax,DWORD PTR [r12+0x8]", x_mov_rm(a, 4, RAX, XM(R12, 8)));
    T("mov    r10d,DWORD PTR [rbx+0x1000]", x_mov_rm(a, 4, R10, XM(RBX, 0x1000)));
    T("mov    eax,DWORD PTR [r14+rcx*1]", x_mov_rm(a, 4, RAX, XMX(R14, RCX, 0, 0)));
    T("mov    eax,DWORD PTR [r14+r9*4+0x10]", x_mov_rm(a, 4, RAX, XMX(R14, R9, 2, 0x10)));
    T("mov    rax,QWORD PTR [rbx+0x58]", x_mov_rm(a, 8, RAX, XM(RBX, 0x58)));
    T("mov    al,BYTE PTR [r14+rax*1]", x_mov_rm(a, 1, RAX, XMX(R14, RAX, 0, 0)));
    T("mov    sil,BYTE PTR [rbx+0x4]", x_mov_rm(a, 1, RSI, XM(RBX, 4)));
    T("mov    ax,WORD PTR [rbx+0x4]", x_mov_rm(a, 2, RAX, XM(RBX, 4)));
    T("mov    DWORD PTR [rbx+0x4c],r15d", x_mov_mr(a, 4, XM(RBX, 0x4c), R15));
    T("mov    BYTE PTR [r14+rcx*1],dil", x_mov_mr(a, 1, XMX(R14, RCX, 0, 0), RDI));
    T("mov    WORD PTR [r13+rdx*1+0x0],cx", x_mov_mr(a, 2, XMX(R13, RDX, 0, 0), RCX));
    T("mov    eax,0x12345678", x_mov_ri(a, 4, RAX, 0x12345678));
    T("mov    r11d,0xffffffff", x_mov_ri(a, 4, R11, 0xffffffffu));
    T("mov    ax,0x1234", x_mov_ri(a, 2, RAX, 0x1234));
    T("mov    cl,0x7f", x_mov_ri(a, 1, RCX, 0x7f));
    T("mov    sil,0x1", x_mov_ri(a, 1, RSI, 1));
    T("movabs rax,0x123456789abcdef0", x_mov_ri(a, 8, RAX, 0x123456789abcdef0ull));
    T("mov    ecx,0x80000000", x_mov_ri(a, 8, RCX, 0x80000000ull));
    T("mov    rdx,0xffffffffffffff80", x_mov_ri(a, 8, RDX, (uint64_t)(int64_t)-128));
    T("mov    DWORD PTR [rbx+0x44],0x1234", x_mov_mi(a, 4, XM(RBX, 0x44), 0x1234));
    T("mov    BYTE PTR [rbx+0x48],0x1", x_mov_mi(a, 1, XM(RBX, 0x48), 1));
    T("mov    WORD PTR [rbx+0x4a],0x5678", x_mov_mi(a, 2, XM(RBX, 0x4a), 0x5678));
    T("xor    eax,eax", x_xor_zero(a, RAX));
    T("xor    r10d,r10d", x_xor_zero(a, R10));
    /* movzx / movsx */
    T("movzx  eax,cl", x_movzx_rr(a, 4, 1, RAX, RCX));
    T("movzx  eax,sil", x_movzx_rr(a, 4, 1, RAX, RSI));
    T("movzx  r9d,r10b", x_movzx_rr(a, 4, 1, R9, R10));
    T("movzx  eax,cx", x_movzx_rr(a, 4, 2, RAX, RCX));
    T("movzx  eax,BYTE PTR [r14+rcx*1]", x_movzx_rm(a, 4, 1, RAX, XMX(R14, RCX, 0, 0)));
    T("movzx  edx,WORD PTR [rbx+0x20]", x_movzx_rm(a, 4, 2, RDX, XM(RBX, 0x20)));
    T("movsx  eax,cl", x_movsx_rr(a, 4, 1, RAX, RCX));
    T("movsx  eax,dil", x_movsx_rr(a, 4, 1, RAX, RDI));
    T("movsx  eax,cx", x_movsx_rr(a, 4, 2, RAX, RCX));
    T("movsxd rax,ecx", x_movsx_rr(a, 8, 4, RAX, RCX));
    T("movsx  eax,BYTE PTR [rbx+0x3]", x_movsx_rm(a, 4, 1, RAX, XM(RBX, 3)));
    T("movsx  eax,WORD PTR [rbx+0x3]", x_movsx_rm(a, 4, 2, RAX, XM(RBX, 3)));
    T("movsxd rax,DWORD PTR [rbx+0x3]", x_movsx_rm(a, 8, 4, RAX, XM(RBX, 3)));
    /* movbe / bswap */
    T("movbe  eax,DWORD PTR [r14+rcx*1]", x_movbe_rm(a, 4, RAX, XMX(R14, RCX, 0, 0)));
    T("movbe  r9d,DWORD PTR [r13+rdx*1+0x0]", x_movbe_rm(a, 4, R9, XMX(R13, RDX, 0, 0)));
    T("movbe  ax,WORD PTR [r14+rcx*1]", x_movbe_rm(a, 2, RAX, XMX(R14, RCX, 0, 0)));
    T("movbe  DWORD PTR [r14+rcx*1],edx", x_movbe_mr(a, 4, XMX(R14, RCX, 0, 0), RDX));
    T("movbe  WORD PTR [r14+rcx*1],dx", x_movbe_mr(a, 2, XMX(R14, RCX, 0, 0), RDX));
    T("bswap  eax", x_bswap(a, 4, RAX));
    T("bswap  r11d", x_bswap(a, 4, R11));
    T("rol    ax,0x8", x_rol16_8(a, RAX));
    /* ALU */
    T("add    eax,ecx", x_alu_rr(a, X_ADD, 4, RAX, RCX));
    T("sub    r8d,r9d", x_alu_rr(a, X_SUB, 4, R8, R9));
    T("cmp    ax,cx", x_alu_rr(a, X_CMP, 2, RAX, RCX));
    T("and    al,dl", x_alu_rr(a, X_AND, 1, RAX, RDX));
    T("or     sil,dil", x_alu_rr(a, X_OR, 1, RSI, RDI));
    T("xor    eax,DWORD PTR [rbx+0x20]", x_alu_rm(a, X_XOR, 4, RAX, XM(RBX, 0x20)));
    T("add    DWORD PTR [rbx+0x20],ecx", x_alu_mr(a, X_ADD, 4, XM(RBX, 0x20), RCX));
    T("sub    BYTE PTR [rbx+0x20],cl", x_alu_mr(a, X_SUB, 1, XM(RBX, 0x20), RCX));
    T("add    eax,0x1", x_alu_ri(a, X_ADD, 4, RAX, 1));
    T("sub    eax,0x1000", x_alu_ri(a, X_SUB, 4, RAX, 0x1000));
    T("cmp    r15d,0xffffff80", x_alu_ri(a, X_CMP, 4, R15, -128));
    T("cmp    r15d,0xffffff7f", x_alu_ri(a, X_CMP, 4, R15, -129));
    T("and    ax,0x7f", x_alu_ri(a, X_AND, 2, RAX, 0x7f));
    T("add    ax,0x1234", x_alu_ri(a, X_ADD, 2, RAX, 0x1234));
    T("cmp    cl,0x41", x_alu_ri(a, X_CMP, 1, RCX, 0x41));
    T("add    sil,0x1", x_alu_ri(a, X_ADD, 1, RSI, 1));
    T("add    DWORD PTR [rbx+0x20],0x8", x_alu_mi(a, X_ADD, 4, XM(RBX, 0x20), 8));
    T("cmp    BYTE PTR [rbx+rax*1+0x1000],0x0", x_alu_mi(a, X_CMP, 1, XMX(RBX, RAX, 0, 0x1000), 0));
    T("cmp    WORD PTR [rbx+0x20],0x1234", x_alu_mi(a, X_CMP, 2, XM(RBX, 0x20), 0x1234));
    T("adc    eax,ecx", x_alu_rr(a, X_ADC, 4, RAX, RCX));
    T("sbb    eax,ecx", x_alu_rr(a, X_SBB, 4, RAX, RCX));
    T("test   eax,eax", x_test_rr(a, 4, RAX, RAX));
    T("test   cx,cx", x_test_rr(a, 2, RCX, RCX));
    T("test   sil,sil", x_test_rr(a, 1, RSI, RSI));
    T("test   al,0x1", x_test_ri(a, 1, RAX, 1));
    T("test   eax,0x80", x_test_ri(a, 4, RAX, 0x80));
    T("test   ax,0x8000", x_test_ri(a, 2, RAX, 0x8000));
    T("test   BYTE PTR [rbx+0x4],0x1", x_test_mi(a, 1, XM(RBX, 4), 1));
    /* unary */
    T("not    eax", x_unary_r(a, X_NOT, 4, RAX));
    T("neg    cx", x_unary_r(a, X_NEG, 2, RCX));
    T("neg    sil", x_unary_r(a, X_NEG, 1, RSI));
    T("mul    ecx", x_unary_r(a, X_MUL, 4, RCX));
    T("imul   ecx", x_unary_r(a, X_IMUL1, 4, RCX));
    T("div    ecx", x_unary_r(a, X_DIV, 4, RCX));
    T("idiv   r8d", x_unary_r(a, X_IDIV, 4, R8));
    T("neg    DWORD PTR [rbx+0x20]", x_unary_m(a, X_NEG, 4, XM(RBX, 0x20)));
    T("inc    eax", x_inc_r(a, 4, RAX));
    T("dec    r10d", x_dec_r(a, 4, R10));
    /* shifts */
    T("shl    eax,1", x_shift_ri(a, X_SHL, 4, RAX, 1));
    T("shl    eax,0x5", x_shift_ri(a, X_SHL, 4, RAX, 5));
    T("shr    ax,0x3", x_shift_ri(a, X_SHR, 2, RAX, 3));
    T("sar    cl,0x7", x_shift_ri(a, X_SAR, 1, RCX, 7));
    T("rol    r9d,0x8", x_shift_ri(a, X_ROL, 4, R9, 8));
    T("ror    sil,1", x_shift_ri(a, X_ROR, 1, RSI, 1));
    T("shl    eax,cl", x_shift_cl(a, X_SHL, 4, RAX));
    T("sar    dx,cl", x_shift_cl(a, X_SAR, 2, RDX));
    T("rol    al,cl", x_shift_cl(a, X_ROL, 1, RAX));
    T("rcr    eax,cl", x_shift_cl(a, X_RCR, 4, RAX));
    /* imul */
    T("imul   eax,ecx", x_imul_rr(a, 4, RAX, RCX));
    T("imul   ax,cx", x_imul_rr(a, 2, RAX, RCX));
    T("imul   eax,DWORD PTR [rbx+0x20]", x_imul_rm(a, 4, RAX, XM(RBX, 0x20)));
    T("imul   eax,ecx,0x10", x_imul_rri(a, 4, RAX, RCX, 16));
    T("imul   eax,ecx,0x1000", x_imul_rri(a, 4, RAX, RCX, 0x1000));
    /* lea */
    T("lea    eax,[rax+rcx*1]", x_lea(a, 4, RAX, XMX(RAX, RCX, 0, 0)));
    T("lea    edx,[rax+rcx*4+0x12]", x_lea(a, 4, RDX, XMX(RAX, RCX, 2, 0x12)));
    T("lea    r15d,[r15-0x10]", x_lea(a, 4, R15, XM(R15, -16)));
    T("lea    eax,[rbx+0x20]", x_lea(a, 4, RAX, XM(RBX, 0x20)));
    T("lea    rax,[rbx+0x20]", x_lea(a, 8, RAX, XM(RBX, 0x20)));
    T("lea    ecx,[rax+0x1234]", x_lea(a, 4, RCX, XM(RAX, 0x1234)));
    /* bit test */
    T("bt     eax,ecx", x_bt_rr(a, X_BT, 4, RAX, RCX));
    T("bts    r8d,r9d", x_bt_rr(a, X_BTS, 4, R8, R9));
    T("btr    eax,ecx", x_bt_rr(a, X_BTR, 4, RAX, RCX));
    T("btc    eax,ecx", x_bt_rr(a, X_BTC, 4, RAX, RCX));
    T("bt     eax,0x1f", x_bt_ri(a, X_BT, 4, RAX, 31));
    T("btc    ax,0x4", x_bt_ri(a, X_BTC, 2, RAX, 4));
    T("popcnt eax,ecx", x_popcnt_rr(a, 4, RAX, RCX));
    T("popcnt r9d,r10d", x_popcnt_rr(a, 4, R9, R10));
    /* setcc / cmov / extension */
    T("sete   al", x_setcc(a, CC_E, RAX));
    T("setb   sil", x_setcc(a, CC_B, RSI));
    T("seto   r9b", x_setcc(a, CC_O, R9));
    T("setl   BYTE PTR [rbx+0x48]", x_setcc_m(a, CC_L, XM(RBX, 0x48)));
    T("cmovne eax,ecx", x_cmov_rr(a, CC_NE, 4, RAX, RCX));
    T("cmovg  r8d,r9d", x_cmov_rr(a, CC_G, 4, R8, R9));
    T("cbw", x_cbw(a));
    T("cwde", x_cwde(a));
    T("cdq", x_cdq(a));
    /* flags, stack */
    T("mov    BYTE PTR [rbx+0x45],ah", x_mov_m_ah(a, XM(RBX, 0x45)));
    T("lahf", x_lahf(a));
    T("sahf", x_sahf(a));
    T("pushf", x_pushfq(a));
    T("popf", x_popfq(a));
    T("cmc", x_cmc(a));
    T("stc", x_stc(a));
    T("clc", x_clc(a));
    T("push   rbx", x_push_r(a, RBX));
    T("push   r12", x_push_r(a, R12));
    T("pop    r15", x_pop_r(a, R15));
    T("pop    rbp", x_pop_r(a, RBP));
    T("ret", x_ret(a));
    T("ud2", x_ud2(a));
    T("int3", x_int3(a));
    T("call   QWORD PTR [rbx+0x90]", x_call_m(a, XM(RBX, 0x90)));
    T("call   rax", x_call_r(a, RAX));
    T("call   r11", x_call_r(a, R11));
    T("jmp    QWORD PTR [rdx+rcx*8]", x_jmp_m(a, XMX(RDX, RCX, 3, 0)));
    T("jmp    rax", x_jmp_r(a, RAX));
    T("jmp    r10", x_jmp_r(a, R10));
    T("nop", x_nop(a, 1));
    T("nop    WORD PTR [rax+rax*1+0x0]", (x_nop(a, 6)));
    /* labels: one backward and one forward rel8, one forward rel32 (objdump prints the targets as absolute addresses: checked by x64_selftest.py by offset) */
    fclose(ef);
    FILE *f = fopen(argv[1], "wb");
    fwrite(buf, 1, (size_t)(A.p - buf), f);
    fclose(f);
    if (A.overflow) { fprintf(stderr, "overflow\n"); return 1; }
    return 0;
}
