"""Join whole-function donors by discovered scope, using symbolic intra-text targets."""
from bisect import bisect_right


def separate(obj):
    entries = sorted((info[0], name) for name, info in obj["functions"].items())
    starts, names = zip(*entries)
    code = bytes.fromhex(obj["text"])
    assert starts[0] == 0 and len(set(starts)) == len(entries)

    def location(addr):
        assert 0 <= addr < len(code)
        j = bisect_right(starts, addr)-1
        return names[j], addr-starts[j]

    chunks = {}
    for index, (a, name) in enumerate(entries):
        b = starts[index+1] if index+1 < len(starts) else len(code)
        attrs = obj["functions"][name][1:]
        assert attrs[0] <= b-a
        body = bytearray(code[a:b])
        calls = {}
        # Same narrow operation grammar as the independent P9c pass.
        for pos in range(2, len(body)-1, 2):
            if body[pos-2:pos] == b"\x4e\xba":
                dest = a+pos+int.from_bytes(body[pos:pos+2], "big", signed=True)
                target, offset = location(dest)
                assert offset == 0
                calls[pos] = target
                body[pos:pos+2] = bytes(2)
        chunks[name] = dict(attrs=attrs, body=bytes(body), calls=calls, refs=[])
    for pos, label, add in obj["relocs"]:
        owner, off = location(pos)
        part = chunks[owner]
        assert off+4 <= len(part["body"])
        part["refs"].append((off, label, location(add) if label == ".text" else add))
    return chunks


def prepare(objects, owners):
    """An absent owner is a claim that the function is constant, also tested on the donors."""
    chunks = {k: separate(obj) for k, obj in objects.items()}
    order = list(chunks[0])
    stable = objects[0]["data"]
    data = {s: v for s, v in stable["symbols"].items() if v[0]}
    imports = {}
    by_state = {s: {} for s in order}
    for k, obj in objects.items():
        assert list(chunks[k]) == order
        for name, part in chunks[k].items():
            state = k & owners.get(name, 0)
            assert part == by_state[name].setdefault(state, part), (k, name)
        other = obj["data"]
        assert other["sections"] == stable["sections"] and other["relocs"] == stable["relocs"]
        assert {s: v for s, v in other["symbols"].items() if v[0]} == data
        for s, info in other["symbols"].items():
            if not info[0]:
                assert imports.setdefault(s, info) == info

    def synthesize(mask):
        selected = {s: by_state[s][mask & owners.get(s, 0)] for s in order}
        text, refs, funcs = bytearray(), [], {}
        for name, part in selected.items():
            funcs[name] = [len(text), *part["attrs"]]
            text.extend(part["body"])
        for name, part in selected.items():
            origin = funcs[name][0]
            for offset, callee in part["calls"].items():
                pos = origin+offset
                text[pos:pos+2] = (funcs[callee][0]-pos).to_bytes(2, "big", signed=True)
            for offset, label, add in part["refs"]:
                if label == ".text":
                    target, off = add
                    assert off < len(selected[target]["body"])
                    add = funcs[target][0]+off
                refs.append([origin+offset, label, add])
        used = {r[-2] for r in refs+stable["relocs"]}
        symbols = {**data, **{s: imports[s] for s in used if s in imports}}
        return dict(text=text.hex(), functions=funcs, relocs=refs, data=dict(stable, symbols=symbols))

    return synthesize
