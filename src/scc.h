#ifndef HERACLES_SCC_H
#define HERACLES_SCC_H

#include <stdint.h>
#include <stdbool.h>

typedef struct {
    uint8_t rr0;
    uint8_t wr[16];
    uint8_t tx_buf;
    uint8_t rx_buf;
} scc_chan_t;

typedef struct {
    scc_chan_t ch[2]; /* 0 = A, 1 = B */
    uint8_t    ptr;
    uint8_t    mie;
    uint8_t    irq_out;
} macplus_scc_t;

void    scc_init(macplus_scc_t *s);
uint8_t scc_read(macplus_scc_t *s, unsigned reg);
void    scc_write(macplus_scc_t *s, unsigned reg, uint8_t val);

#endif /* HERACLES_SCC_H */
