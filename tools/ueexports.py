# List UE2 package exports as "Class Outer.Name size" for diffing two builds.
import struct, sys
def ci(b, p):
    b0 = b[p]; p += 1; v = b0 & 0x3f
    if b0 & 0x40:
        sh = 6
        while True:
            x = b[p]; p += 1; v |= (x & 0x7f) << sh; sh += 7
            if not x & 0x80: break
    return (-v if b0 & 0x80 else v), p
b = open(sys.argv[1], "rb").read()
ver = struct.unpack_from("<H", b, 4)[0]
ncount, noff, ecount, eoff, icount, ioff = struct.unpack_from("<IIIIII", b, 12)
p = noff; names = []
for _ in range(ncount):
    l, p = ci(b, p); names.append(b[p:p + l - 1].decode("latin-1")); p += l + 4
p = ioff; imports = []
for _ in range(icount):
    cp, p = ci(b, p); cn, p = ci(b, p); p += 4; on, p = ci(b, p); imports.append(names[on])
p = eoff; exports = []
for _ in range(ecount):
    cls, p = ci(b, p); sup, p = ci(b, p); pkg = struct.unpack_from("<i", b, p)[0]; p += 4; on, p = ci(b, p); p += 4
    size, p = ci(b, p); off = 0
    if size > 0: off, p = ci(b, p)
    exports.append((cls, pkg, names[on], size))
def cname(i):
    return imports[-i - 1] if i < 0 else (exports[i - 1][2] if i > 0 else "Class")
def full(i):
    parts = []
    while i:
        parts.append(exports[i - 1][2]); i = exports[i - 1][1]
    return ".".join(reversed(parts))
for idx, (cls, pkg, name, size) in enumerate(exports, 1):
    print(f"{cname(cls)}\t{full(idx)}\t{size}")
