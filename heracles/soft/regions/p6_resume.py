"""Lift one enumerated, re-entering stage loop. Do not interpret chess effects."""
import hashlib
import re

# (restrict interior edges, replace the resumable state, narrow cursors)
ARMS = dict(cursor=(0, 0, 1), thread=(0, 1, 0), edges=(1, 0, 0),
            both=(1, 1, 0), small=(1, 0, 1), fused=(1, 1, 1))
STATE = r"\bSTG_[A-Z0-9_]+\b"
PIN = "a8343bfcd9e4413d8ad0803e575c54f3cf3c939c1d85eecd7c088b42edc0a53a"
HEADER = "        while (m == MV_NONE) {\n"
AFTER = "        if (m == MV_NONE) break;"
CONTROL = "    sint stage = STG_TT;\n"
CURSOR = """    sint idx = 0, cnt = 0;
    sint q_pos_end = 0, q_neg_start = 0, q_spec_end = 0;
"""
NATIVE = "#if defined(__m68k__) || defined(P6_NATIVE)\n"


def lift(text):
    enum = text[text.index("    STG_TT = 0,"):]
    states = re.findall(STATE, enum[:enum.index("};")])
    assert len(states) == len(set(states)) and states[0] == "STG_TT" and states[-1] == "STG_DONE"
    assert text.count(HEADER) == text.count(AFTER) == text.count(CONTROL+CURSOR) == 1
    original = text[text.index(HEADER):text.index(AFTER)]
    assert hashlib.sha256(original.encode()).hexdigest() == PIN
    sections = re.split(r"^            (?:} else )?if \(stage == ("+STATE+r")\) \{\n", original, flags=re.M)
    assert sections[0] == HEADER and sections[1::2] == states[:-1]
    bottom = "            } else {\n                break;\n            }\n        }\n\n"
    assert sections[-1].endswith(bottom)
    sections[-1] = sections[-1][:-len(bottom)]
    bodies = dict(zip(states[:-1], sections[2::2], strict=True))
    edges = {}
    for k, body in bodies.items():
        # In this grammar all state writes are simple, non-aliased and
        # assign either a single enum constant or a binary selection.
        assert not re.search(r"\b(?:goto|return|switch|while)\b", body)
        assert not ("continue;" in body and "for (" in body)
        writes = list(re.finditer(r"\bstage = (.*?);", body))
        assert len(writes) == len(re.findall(r"\bstage\b", body))
        # Include the prior token unless the *first operation* kills it.
        targets = set() if body.lstrip().startswith("stage = ") else {k}
        for w in writes:
            rhs = w[1]
            assert re.fullmatch(STATE, rhs) or re.fullmatch(r"\(cnt > 0\) \? "+STATE+" : "+STATE, rhs)
            targets.update(re.findall(STATE, rhs))
        assert targets and targets <= set(states)
        edges[k] = sorted(targets, key=states.index)
    return original, states, bodies, edges


def token(k, address):
    return "&&P6_"+k if address else k


def translate(text, address):
    return re.sub(STATE, lambda m: token(m[0], address), text)


def event(tag, states, address):
    # Native diagnostics only. Encode the next token independently
    # of the current PC. On entering a handler they must agree.
    field = "".join(f"stage == {token(k, address)} ? {i} : " for i, k in enumerate(states))+"999"
    return f"            P6_LOG({tag}, ({field}));\n"


def lower(states, bodies, edges, direct, address, log):
    out = [HEADER]
    if address:
        out.append("            goto *stage;\n")
    else:
        out.append("            switch (stage) {\n")
        out.extend(f"            case {k}: goto P6_{k};\n" for k in states)
        out.append("            }\n            break;\n")
    for i, (k, body) in enumerate(bodies.items()):
        out.append(f"        P6_{k}: {{\n")
        if log:
            out.append(event(i, states, address))
        tail = ""
        if direct and "continue;" in body:
            tail = f"        P6_end_{k}:\n"
            body = body.replace("continue;", f"goto P6_end_{k};")
        out.extend([translate(body, address), "            }\n", tail])
        if not direct:
            out.append("            continue;\n")
            continue
        # A nonempty yield must leave the loop; an empty one must
        # re-enter a handler *without* resetting the per-move locals.
        out.append("            if (m != MV_NONE) break;\n")
        for dst in edges[k][:-1]:
            out.append(f"            if (stage == {token(dst, address)}) goto P6_{dst};\n")
        out.append(f"            goto P6_{edges[k][-1]};\n")
    out.append(f"        P6_{states[-1]}:\n            break;\n        }}\n\n")
    return "".join(out)


LOG = """
static FILE *p6_log;
#define P6_LOG(here, token) do { \\
    uint16_t record[] = { here, token, ply, m, m_hist, have_hist, is_bad_cap, \\
        idx, cnt, q_pos_end, q_neg_start, q_spec_end, n_bad, bad_i, skip_quiets }; \\
    if ((here != 99 && here != (token)) || (token) == 999 || \\
        idx < 0 || idx > MAX_MOVES || cnt < 0 || cnt > MAX_MOVES || \\
        q_spec_end < 0 || q_pos_end < q_spec_end || q_neg_start < q_pos_end || \\
        q_neg_start > MAX_MOVES) abort(); \\
    if (!p6_log) p6_log = fopen("transitions.bin", "wb"); \\
    if (!p6_log || fwrite(record, sizeof record, 1, p6_log) != 1) abort(); \\
} while (0)
"""


def generate(text, key, log=False):
    assert key in ARMS or (key == "base" and log)
    direct, address, narrow = ARMS.get(key, (False, False, False))
    original, states, bodies, edges = lift(text)
    decl = translate(CONTROL.replace("sint stage", "void *stage") if address else CONTROL, address)
    if narrow:
        decl += '    _Static_assert(MAX_MOVES < 32768, "P6 cursor");\n'
    decl += CURSOR.replace("sint", "int16_t") if narrow else CURSOR
    if direct or address:
        new = lower(states, bodies, edges, direct, address, log)
    else:
        new = original
        if log:
            for i, k in enumerate(bodies):
                line = f"if (stage == {k}) {{\n"
                assert new.count(line) == 1
                new = new.replace(line, line+event(i, states, False))
    if log:
        new += event(99, states, address)
    if decl != CONTROL+CURSOR:
        text = text.replace(CONTROL+CURSOR, NATIVE+decl+"#else\n"+CONTROL+CURSOR+"#endif\n")
    if new != original:
        text = text.replace(original, NATIVE+new+"#else\n"+original+"#endif\n")
    if address:
        # Only the two quiet-pruning sites can observe the token after
        # a yield. They see the successor token, never the handler PC.
        head, tail = text.split(AFTER)
        assert len(re.findall(r"\bstage\b", tail)) == tail.count("stage == STG_QUIET") == 2
        pred = "(stage == &&P6_STG_QUIET)"
        tail = tail.replace("stage == STG_QUIET", "P6_IN_QUIET")
        text = (head+NATIVE+f"#define P6_IN_QUIET {pred}\n#else\n#define P6_IN_QUIET "
                "(stage == STG_QUIET)\n#endif\n"+AFTER+tail)
        text = text.replace("    if (legal == 0) {", "#undef P6_IN_QUIET\n    if (legal == 0) {")
    if log:
        text = LOG+text
    return text, dict(states=states, edges=edges, body=hashlib.sha256(original.encode()).hexdigest())


def install(src, key, log=False):
    path = src/"engine/search.c"
    text, data = generate(path.read_text(), key, log)
    path.write_text(text)
    return data
