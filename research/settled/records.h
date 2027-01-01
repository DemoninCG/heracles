/* Little-endian input records shared by the observer and tactical solver. */
enum { PER_CELL=6, DEEP_Q=4 };
typedef struct {
    int16_t h,s,mat,phase,side,rights,ep,clock,kind,depth;
    uint8_t pc[64];
} Stop;
typedef struct {
    int16_t id,cell,draw,member,node,beta,ply,observed,live,returned_h,returned_s,iteration;
    uint16_t sequence[MAX_PLY],hpath[DEEP_Q],spath[DEEP_Q];
    Stop root,hl,sl;
} Lesson;
_Static_assert(sizeof(Stop)==84 && sizeof(Lesson)==420,"lesson layout");
