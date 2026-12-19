/* D24: replay real slot lifetimes. A link is an edge to an earlier
 * still-live slot. Its eventual owner may not yet have a score. */
#include <assert.h>
#include <stdint.h>
#include <stddef.h>

typedef struct { uint8_t kind,slot,x,y; } Event;
typedef struct { int64_t eligible, broken, copied, hits, walks, clocks, charged, low; } Stats;

void simulate(const Event *data, size_t n, const uint8_t *mask, int all,
              Stats *out, int roots)
{
    int r = 0, origin[68] = {0}, known[68] = {0};
    for (size_t pos=0; pos<n; ++pos) {
        Event e = data[pos];
        int i = e.slot;
        assert(i<68 && r<roots);
        Stats *s = out+r;
        switch (e.kind) {
        case 0: /* refresh */
            known[0] = 0;
            break;
        case 1: /* ineligible push */
            origin[i] = i;
            known[i] = 0;
            break;
        case 2: /* quiet N/B/R/Q */
            assert(i && e.x<128 && e.y<128 && e.x/32==e.y/32);
            ++s->eligible;
            if (e.x!=e.y && (mask[e.x] || mask[e.y])) {
                ++s->broken;
                origin[i] = i;
            } else origin[i] = origin[i-1];
            known[i] = 0;
            break;
        case 3: /* synchronization, one step of both views */
            if (origin[i]!=i) s->copied += 2;
            break;
        case 4: /* C route */
            ++s->low;
            if (!all) break;
            /* fall through */
        case 5: /* demand */
            ++s->charged;
            s->walks += i-origin[i];
            if (known[origin[i]]) {
                ++s->hits;
                s->clocks += e.x+256*e.y;
            }
            known[origin[i]] = 1;
            break;
        case 6: /* end of decision */
            ++r;
            break;
        case 7: /* standalone, no active slots */
            if (all || e.x) ++s->charged;
            if (!e.x) ++s->low;
            break;
        default: assert(0);
        }
    }
    assert(r==roots);
}
