#!/usr/bin/env python3
"""DX7 SYX (single voice or 32-voice bank) -> Python PATCHES list for gen_fm6_patches.py

  dx7-to-fm6-converter.py bank.syx [other.syx ...] [--label LABEL] [--index N]

Accepts:
  * a 32-voice bank (4104 bytes)                     <- converts all 32 voices (or one if --index N is given)
  * a raw 4096-byte bank (32 x 128 bytes without header)
  * a single-voice dump (F0 43 0n 00 01 1B <155 bytes> cs F7, 163 bytes)
  * a raw 155-byte VCED block
  * a raw 128-byte packed voice

Writes the output to <original_filename>.py containing the complete PATCHES = [ ... ] Python list,
with all operator and voice parameters explicitly written out.
"""
import sys

OP_ORDER = ["r", "l", "ol", "fc", "ff", "det", "mode", "kvs", "ams", "rs", "bp", "ld", "rd", "lc", "rc"]
V_ORDER = ["fb", "oks", "pr", "pl", "lfs", "lfd", "lpmd", "lamd", "lks", "lfw", "lpms", "trnsp"]


def unpack(b):
    """128-byte packed record -> 155-byte VCED (inverse of gen_fm6_patches.pack)"""
    v = []
    for k in range(6):
        o = b[k * 17:k * 17 + 17]
        v += o[0:11]
        v += [o[11] & 3, (o[11] >> 2) & 3,          # LC, RC
              o[12] & 7, o[13] & 3,                 # RS, AMS
              (o[13] >> 2) & 7, o[14],              # KVS, OL
              o[15] & 1, (o[15] >> 1) & 31, o[16],  # mode, FC, FF
              (o[12] >> 3) & 15]                    # DET
    v += b[102:111]                                  # pitch EG (8) + algorithm
    v += [b[111] & 7, (b[111] >> 3) & 1]             # feedback, osc key sync
    v += b[112:116]                                  # LFO speed, delay, PMD, AMD
    v += [b[116] & 1, (b[116] >> 1) & 7, (b[116] >> 4) & 7, b[117]]  # LFO sync, wave, PMS, transpose
    v += b[118:128]                                  # name
    return v


def extract_voices(data, index=None):
    """Return a list of 155-byte VCED lists from any supported container."""
    n = len(data)
    if n == 4104 and data[0] == 0xF0:                # 32-voice bank with SysEx header
        if data[3] != 0x09 or data[4] != 0x20 or data[5] != 0x00:
            print("warning: unexpected DX7 bank header bytes (continuing anyway)", file=sys.stderr)
        body = list(data[6:4102])
        if (-sum(body)) & 0x7F != data[4102]:
            print("warning: bank checksum mismatch (continuing anyway)", file=sys.stderr)
        if index is not None:
            if not (0 <= index < 32):
                sys.exit("--index must be between 0 and 31")
            o = 6 + index * 128
            return [unpack(list(data[o:o + 128]))]
        return [unpack(list(data[6 + i * 128:6 + (i + 1) * 128])) for i in range(32)]

    if n == 4096:                                    # raw 32-voice bank without SysEx wrapper
        if index is not None:
            if not (0 <= index < 32):
                sys.exit("--index must be between 0 and 31")
            o = index * 128
            return [unpack(list(data[o:o + 128]))]
        return [unpack(list(data[i * 128:(i + 1) * 128])) for i in range(32)]

    if index is not None:
        sys.exit("--index only makes sense for a 32-voice bank")

    if n == 163 and data[0] == 0xF0:                 # single voice dump
        if data[3] != 0x00 or data[4] != 0x01 or data[5] != 0x1B:
            sys.exit("not a DX7 single-voice dump (format byte / size header mismatch)")
        body = list(data[6:161])
        if (-sum(body)) & 0x7F != data[161]:
            print("warning: checksum mismatch (continuing anyway)", file=sys.stderr)
        return [body]

    if n == 155:
        return [list(data)]

    if n == 128:
        return [unpack(list(data))]

    sys.exit(f"unsupported size {n} bytes (expected 4104 / 4096 for a bank, or 163 / 155 / 128 for a single voice)")


def decode(v):
    ops = []
    for k in range(6):                               # file order is OP6..OP1
        o = v[k * 21:k * 21 + 21]
        ops.append(dict(r=tuple(o[0:4]), l=tuple(o[4:8]), bp=o[8], ld=o[9], rd=o[10], lc=o[11], rc=o[12],
                        rs=o[13], ams=o[14], kvs=o[15], ol=o[16], mode=o[17], fc=o[18], ff=o[19], det=o[20]))
    ops.reverse()                                    # -> OP1..OP6
    vo = dict(pr=tuple(v[126:130]), pl=tuple(v[130:134]), alg=v[134] + 1, fb=v[135], oks=v[136], lfs=v[137],
              lfd=v[138], lpmd=v[139], lamd=v[140], lks=v[141], lfw=v[142], lpms=v[143], trnsp=v[144])
    name = "".join(chr(c) if 32 <= c < 127 else " " for c in v[145:155]).rstrip()
    return ops, vo, name


def fmt(x):
    return str(x) if not isinstance(x, tuple) else "(" + ", ".join(map(str, x)) + ")"


def op_text(o):
    parts = [f"{key}={fmt(o[key])}" for key in OP_ORDER]
    return "op(" + ", ".join(parts) + ")"


def patch_text(v, label=None):
    ops, vo, name = decode(v)
    label = label or name or "PATCH"
    safe_label = repr(label)
    safe_name = repr(name)
    ind = "    "
    out = [f'{ind}({safe_label}, voice({safe_name}, {vo["alg"]}, [']
    for i, o in enumerate(ops):
        out.append(f"{ind}    {op_text(o)}" + ("]," if i == 5 else ","))
    parts = [f"{key}={fmt(vo[key])}" for key in V_ORDER]
    out.append(f"{ind}    " + ", ".join(parts) + ")),")
    return "\n".join(out)


def build_python_file(voices, custom_label=None):
    entries = []
    for idx, v in enumerate(voices):
        if custom_label:
            lbl = f"{custom_label}_{idx + 1:02d}" if len(voices) > 1 else custom_label
        else:
            lbl = None
        entries.append(patch_text(v, lbl))
    return "PATCHES = [\n" + "\n".join(entries) + "\n]\n"


def main(argv):
    label, index, files = None, None, []
    it = iter(argv)
    for a in it:
        if a == "--label":
            label = next(it)
        elif a == "--index":
            index = int(next(it))
        else:
            files.append(a)
    if not files:
        sys.exit(__doc__)

    for f in files:
        with open(f, "rb") as fp:
            data = fp.read()
        voices = extract_voices(data, index)
        py_content = build_python_file(voices, label if len(files) == 1 else None)
        out_path = f"{f}.py"
        with open(out_path, "w", encoding="utf-8") as out_fp:
            out_fp.write(py_content)
        print(f"Écrit : {out_path} ({len(voices)} patch(s))")


if __name__ == "__main__":
    main(sys.argv[1:])