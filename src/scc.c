#include "scc.h"
#include <string.h>

void scc_init(macplus_scc_t *s)
{
    memset(s, 0, sizeof(*s));
    /* RR0: Tx Buffer Empty (0x04) | DCD/Sync defaults */
    s->ch[0].rr0 = 0x04 | 0x40;
    s->ch[1].rr0 = 0x04 | 0x40;
}

/* reg = (addr >> 1) & 3:
 *   0 = Channel B Control
 *   1 = Channel A Control
 *   2 = Channel B Data
 *   3 = Channel A Data
 */
uint8_t scc_read(macplus_scc_t *s, unsigned reg)
{
    int c = (reg & 1) ? 0 : 1; /* bit 0: 1=A, 0=B */
    if (reg & 2) {
        return s->ch[c].rx_buf;
    }
    uint8_t p = s->ptr;
    s->ptr = 0;
    switch (p) {
    case 0: return s->ch[c].rr0;
    case 1: return 0x01; /* All Sent */
    case 2: return s->ch[1].wr[2];
    case 3: return 0x00; /* No pending interrupts */
    case 8: return s->ch[c].rx_buf;
    case 10: return 0x00;
    case 12: return s->ch[c].wr[12];
    case 13: return s->ch[c].wr[13];
    case 15: return s->ch[c].wr[15];
    default: return 0x00;
    }
}

void scc_write(macplus_scc_t *s, unsigned reg, uint8_t val)
{
    int c = (reg & 1) ? 0 : 1;
    if (reg & 2) {
        s->ch[c].tx_buf = val;
        return;
    }
    uint8_t p = s->ptr;
    s->ptr = 0;
    if (p == 0) {
        s->ptr = val & 0x07u;
        if ((val & 0x38u) == 0x08u) {
            s->ptr |= 0x08u; /* Point High */
        }
        s->ch[c].wr[0] = val;
    } else {
        s->ch[c].wr[p & 0x0Fu] = val;
        if (p == 9) {
            s->mie = (val & 0x08) ? 1 : 0;
            if ((val & 0xC0) == 0xC0) {
                scc_init(s);
            }
        }
    }
}
