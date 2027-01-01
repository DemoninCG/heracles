/* One persistent engine per player per worker. Public history comes in
 * with each command. Existing private memory survives until "new". */
static int configure_active(const char *name, const Board *b, unsigned cap) {
    for (int i = TIMING; i <= OPEN; ++i) {
        size_t len = strlen(policies[i]);
        if (strncmp(name, policies[i], len)) continue;
        char *end;
        long slots = strtol(name+len, &end, 10);
        if (slots <= 0 || (unsigned long)slots > cap/8 || cap % slots) return 0;
        int clip = 0;
        if (*end == 'c') clip = (int)strtol(end+1, &end, 10);
        if (*end || clip < 0 || clip > 500) return 0;
        buyer = (Buyer){.rule = i, .limit = clip, .block = (int)cap/slots, .used = -1,
                        .seed = b->hash, .prior = {{-SCORE_INF,SCORE_INF}}};
        return 1;
    }
    return 0;
}

static Played play_as(Board *b, const char *name, unsigned cap) {
    if (name[1] == 0 && strchr("HRS", *name)) return policy(b, *name, cap);
    if (bit_model) {
        bit_stats=(BitStats){0};
        Result r=choose_move(b,cap,0,NULL);
        return (Played){r,bit_stats.visits,r.nodes};
    }
    if (q_policy) {
        setup_q();
        Result x=choose_move(b,cap,0,NULL);
        mixing=false;
        return (Played){x,role.paid,x.nodes};
    }
    if (cross || *name == 'r') {
        char *end;
        long mask = cross ? 0 : strtol(name+1, &end, 10);
        if (!cross && (*end || mask < 0 || mask > 15)) abort();
        memset(&role, 0, sizeof role);
        role.mask = (unsigned)mask;
        mixing = true;
        Result x = choose_move(b, cap, 0, NULL);
        mixing = false;
        return (Played){x, role.paid, x.nodes};
    }
    if (!configure_active(name, b, cap)) abort();
    buying = true;
    Result x = choose_move(b, cap, 0, NULL);
    buying = false;
    return (Played){x, (unsigned)buyer.purchases, x.nodes};
}

static int server(const char *net, const char *allowance, const char *name) {
    unsigned cap = (unsigned)strtoul(allowance, NULL, 10);
    if (!cap || cap % 64 || cap > 1048576 || !tt_init(1u << 20)) return 2;
    cross = cross_policy(name);
    q_policy = identify_q(name);
    if (!strncmp(name,"bits:",5)) set_bit_mode(name,net);
    if (!strcmp(name,"qtag")) set_bit_mode("identity",net);
    if (!bit_model && strcmp(name, "H") && cross!=XZERO && cross!=XBIAS && cross!=XCAL) open_teacher(net);
    if (!strcmp(name, "R")) {
        room = cap + 1;
        calls = calloc(room, sizeof(Call));
        if (!calls) return 2;
    }
    if (cross || *name == 'r' || q_policy) {
        memo = calloc(MEMO_N, sizeof(*memo));
        if (!cross) waiting = calloc(EVAL_TT_SIZE, sizeof(*waiting));
        if (!memo || (!cross && !waiting)) return 2;
    }
    Board b;
    board_set_startpos(&b);
    char input[8192];
    printf("ready\n");
    fflush(stdout);
    while (fgets(input, sizeof input, stdin)) {
        if (!strncmp(input, "quit", 4)) break;
        if (!strncmp(input, "new", 3)) {
            new_game();
            if (memo) memset(memo, 0, sizeof(*memo)*MEMO_N);
            printf("ready\n");
        } else {
            load(&b, input);
            print_play(play_as(&b, name, cap));
            printf("\n");
        }
        fflush(stdout);
    }
    free(memo);
    free(waiting);
    free(calls);
    tt_free();
    return ferror(stdin) || ferror(stdout);
}
