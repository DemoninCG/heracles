# D63 · Retro68 constraint preflight

Before any engine build, compiled just `pulse.h` with a dummy context,
`check_time_slow` declaration and `int sample(void){return pulse_charge();}`
under the production compiler (`m68k-apple-macos-gcc` 16.1.0, -m68000
-O3 -std=c99 -S, Z defines). Host syntax passed, but the target rejected
the read/write `"+m"` memory output: `the target does not support
'asm goto' with outputs in 'asm'`.

Use a global symbol for the one-byte operand and a memory clobber at
both exits. The isolated target now emits ADDQ.B 4 and BEQ.W. Charge
any register allocation consequences of the stronger barrier. The
first header SHA-256 was
`4e3389dffc3303a6cb184d4f93a63deb14541948d83d9e9606bb98de3bbfea36`.
Recover by replacing `uint8_t pulse_phase;` with `static uint8_t
pulse_phase;`, `,pulse_phase\n` with `,%0\n` in each asm string
and `: : : "cc", "memory"` with `: "+m"(pulse_phase) : : "cc"`.
This is the mechanical correction; no production timings or running
searches informed it.
