#!/usr/bin/env python3
"""Calm surfaces for the stream: puts DM-Goliath's metal panels into a copy of the stock ArenaTex.utx.

The bench maps' stone and brick change almost every pixel when the camera moves, which the video encoder cannot keep up
with. The copy has the same size and package GUID, so the client still joins; only the stream client uses it (its
Stream.ini lists the copy's directory before ../Textures). The maps and the measuring clients keep the stock file.
  uv run --with pillow python calm_textures.py <UT2004>/Textures OUT.utx
"""
import io
import struct
import sys

from PIL import Image

# texture of the bench maps: (package, texture shown instead, brightness: the bench maps have no lighting, Goliath does)
LOOK = {
    "walkway2": ("Phobos2_cp", "cp_phoboswalltile1", 1.0),   # floor
    "dirtyblocks3": ("Shiptech2", "wal43CS", 1.75),          # walls
    "coalrock": ("Shiptech2", "wal43CS", 0.8),               # ceiling
    "lrgdwllblock": ("Shiptech2", "wal43CS", (3.6, 2.5, 1.2)),   # lift and its ledge (DM-NetBench3): amber
}


class Package:
    def __init__(self, data):
        self.d = data
        sig, _, _, _, nc, no, ec, eo, _, _ = struct.unpack_from("<IHHIIIIIII", data)
        if sig != 0x9E2A83C1:
            raise ValueError("not an Unreal package")
        self.names, p = [], no
        for _ in range(nc):
            n, p = self.index(p)
            self.names.append(data[p:p + n - 1].decode("latin1"))
            p += n + 4
        self.exports, p = [], eo   # (name, offset)
        for _ in range(ec):
            _, p = self.index(p)
            _, p = self.index(p)
            n, p = self.index(p + 4)
            size, p = self.index(p + 4)
            off = 0
            if size:
                off, p = self.index(p)
            self.exports.append((self.names[n], off))

    def index(self, p):
        """Unreal's compact index."""
        b = self.d[p]
        p += 1
        neg, v, shift, more = b & 128, b & 63, 6, b & 64
        while more:
            b = self.d[p]
            p += 1
            v |= (b & 127) << shift
            shift += 7
            more = b & 128
        return (-v if neg else v), p

    def properties(self, p):
        """{name: offset of the value} and the offset after them."""
        out = {}
        while True:
            n, p = self.index(p)
            if self.names[n] == "None":
                return out, p
            info = self.d[p]
            p += 1
            kind, size = info & 15, info >> 4 & 7
            if kind == 10:
                _, p = self.index(p)
            if size < 5:
                size = (1, 2, 4, 12, 16)[size]
            else:
                width = 1 << size - 5
                size = int.from_bytes(self.d[p:p + width], "little")
                p += width
            if kind == 3:
                size = 0
            elif info & 128:
                if self.d[p] & 128:
                    raise ValueError("long array index")
                p += 1
            out.setdefault(self.names[n], p)
            p += size


def picture(pkg, name):
    """The largest mip of a DXT texture."""
    off = next(o for n, o in pkg.exports if n.lower() == name.lower() and o)
    props, p = pkg.properties(off)
    code = {3: b"DXT1", 7: b"DXT3", 8: b"DXT5"}[pkg.d[props["Format"]]]
    _, p = pkg.index(p)
    size, p = pkg.index(p + 4)
    w, h = struct.unpack_from("<ii", pkg.d, p + size)
    dds = struct.pack("<4s7I44s2I4s10I", b"DDS ", 124, 0x1007, h, w, size, 0, 1, bytes(44), 32, 4, code, *[0] * 5, 0x1000, *[0] * 4)
    return Image.open(io.BytesIO(dds + pkg.d[p:p + size])).convert("RGB")


def look(textures, package, name, gain):
    """The picture as 256 x 256, and its palette."""
    im = picture(Package(open(f"{textures}/{package}.utx", "rb").read()), name).resize((256, 256), Image.Resampling.LANCZOS)
    gain = gain if isinstance(gain, tuple) else (gain,) * 3
    im = im.point([min(255, round(v * g)) for g in gain for v in range(256)])
    return im, im.quantize(256, dither=Image.Dither.NONE)


def calm(textures):
    data = open(f"{textures}/ArenaTex.utx", "rb").read()
    pkg, out, todo = Package(data), bytearray(data), dict(LOOK)
    for name, off in pkg.exports:
        if name not in todo:
            continue
        im, pal256 = look(textures, *todo.pop(name))
        props, p = pkg.properties(off)
        if "Format" in props:
            raise ValueError(f"{name}: not a palette texture")
        pal, _ = pkg.index(props["Palette"])
        _, q = pkg.properties(pkg.exports[pal - 1][1])
        count, q = pkg.index(q)
        if count != 256:
            raise ValueError(f"{name}: palette of {count}")
        colours = bytes(pal256.getpalette()).ljust(768, b"\0")
        for i in range(256):
            out[q + 4 * i:q + 4 * i + 4] = colours[3 * i:3 * i + 3] + b"\xff"
        mips, p = pkg.index(p)
        for _ in range(mips):
            size, p = pkg.index(p + 4)
            w, h = struct.unpack_from("<ii", data, p + size)
            if w != h or size != w * h:
                raise ValueError(f"{name}: unexpected mip {w}x{h}, {size} bytes")
            out[p:p + size] = im.resize((w, w), Image.Resampling.BOX).quantize(palette=pal256, dither=Image.Dither.NONE).tobytes()
            p += size + 10
    if todo:
        raise ValueError(f"missing textures: {', '.join(todo)}")
    assert len(out) == len(data)
    return bytes(out)


if __name__ == "__main__":
    result = calm(sys.argv[1])
    open(sys.argv[2], "wb").write(result)
