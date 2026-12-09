#!/usr/bin/env python3
"""DX7 single-voice SYX -> source text for PATCHES in gen_fm6_patches.py

  syx2fm6.py patch.syx [patch2.syx ...] [--label LABEL] [--index N]

Accepts:
  * a single-voice dump  (F0 43 0n 00 01 1B <155 bytes> cs F7, 163 bytes)  <- the normal case
  * a raw 155-byte VCED block
  * a raw 128-byte packed voice (one record of a 32-voice bank)
  * a 32-voice bank (4104 bytes) together with --index N (0..31), to pull one voice out of it

Output is the ("LABEL", voice("NAME", alg, [op(...) x6], ...)) entry, ready to paste in PATCHES.
Defaults of op() / voice() are omitted, exactly as in the hand-written patches.
"""
import sys

# defaults, same as gen_fm6_patches.op() / voice()
OP_DEF = dict(r=(99, 99, 99, 99), l=(99, 99, 99, 0), ol=0, fc=1, ff=0, det=7, mode=0, kvs=0, ams=0, rs=0,
              bp=39, ld=0, rd=0, lc=0, rc=0)
V_DEF = dict(oks=1, pr=(99, 99, 99, 99), pl=(50, 50, 50, 50), lfs=35, lfd=0, lpmd=0, lamd=0, lks=1, lfw=0,
             lpms=3, trnsp=24)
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


def extract(data, index=None):
    """return the 155-byte VCED list from any supported container"""
    n = len(data)
    if n == 4104 and data[0] == 0xF0:                # 32-voice bank
        if index is None:
            names = [bytes(data[6 + i * 128 + 118:6 + i * 128 + 128]).decode("ascii", "replace")
                     for i in range(32)]
            sys.exit("this is a 32-voice BANK, pick a voice with --index N:\n" +
                     "\n".join(f"  {i:2d}  {s}" for i, s in enumerate(names)))
        o = 6 + index * 128
        return unpack(list(data[o:o + 128]))
    if index is not None:
        sys.exit("--index only makes sense for a 32-voice bank")
    if n == 163 and data[0] == 0xF0:                 # single voice dump
        if data[3] != 0x00 or data[4] != 0x01 or data[5] != 0x1B:
            sys.exit("not a DX7 single-voice dump (format byte / size header mismatch)")
        body = list(data[6:161])
        if (-sum(body)) & 0x7F != data[161]:
            print("warning: checksum mismatch (continuing anyway)", file=sys.stderr)
        return body
    if n == 155:
        return list(data)
    if n == 128:
        return unpack(list(data))
    sys.exit(f"unsupported size {n} bytes (expected 163 / 155 / 128, or 4104 with --index)")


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
    parts = []
    for key in OP_ORDER:
        if key == "ol" or o[key] != OP_DEF[key]:     # ol always shown, as in the existing patches
            parts.append(f"{key}={fmt(o[key])}")
    return "op(" + ", ".join(parts) + ")"


def patch_text(v, label=None):
    ops, vo, name = decode(v)
    label = label or name or "PATCH"
    ind = "    "
    out = [f'{ind}("{label}", voice("{name}", {vo["alg"]}, [']
    for i, o in enumerate(ops):
        out.append(f"{ind}    {op_text(o)}" + ("]," if i == 5 else ","))
    parts = [f"fb={vo['fb']}"]                       # fb and lpms always shown
    for key in V_ORDER[1:]:
        if key == "lpms" or vo[key] != V_DEF[key]:
            parts.append(f"{key}={fmt(vo[key])}")
    out.append(f"{ind}    " + ", ".join(parts) + ")),")
    return "\n".join(out)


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
        data = open(f, "rb").read()
        print(patch_text(extract(data, index), label if len(files) == 1 else None))


if __name__ == "__main__":
    main(sys.argv[1:])