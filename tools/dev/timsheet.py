"""timsheet.py OUT.png FILE... : contact sheet of every TIM in the extracted files (dev only)."""
import struct, sys
from PIL import Image


def tims(d):
    o = 0
    while o + 20 <= len(d):
        if d[o:o + 4] == b'\x10\0\0\0' and struct.unpack_from('<I', d, o + 4)[0] in (8, 9):
            bpp = 4 if d[o + 4] & 3 == 0 else 8
            l, _, _, w, h = struct.unpack_from('<IHHHH', d, o + 8)
            if l == 12 + w * h * 2:
                pal = struct.unpack_from('<%dH' % (w * h), d, o + 20)
                p = o + 8 + l
                l2, _, _, w, h = struct.unpack_from('<IHHHH', d, p)
                if l2 == 12 + w * h * 2 and w:
                    px = d[p + 12:p + l2]
                    if bpp == 4:
                        px = bytes(v for b in px for v in (b & 15, b >> 4))
                    yield o, px, pal, w * (4 if bpp == 4 else 2), h
                    o = p + l2
                    continue
        o += 4


def main():
    items = []
    for f in sys.argv[2:]:
        for o, px, pal, w, h in tims(open(f, 'rb').read()):
            im = Image.new('RGB', (w, h))
            col = [((c & 31) << 3, (c >> 5 & 31) << 3, (c >> 10 & 31) << 3) for c in pal]
            im.putdata([col[v] if v < len(col) else (255, 0, 255) for v in px])
            items.append(im)
    x = y = rh = 0
    pos = []
    for im in items:
        if x + im.width > 1000:
            x, y, rh = 0, y + rh + 2, 0
        pos.append((x, y))
        x, rh = x + im.width + 2, max(rh, im.height)
    out = Image.new('RGB', (1000, y + rh), (0, 60, 0))
    for im, p in zip(items, pos):
        out.paste(im, p)
    out.save(sys.argv[1])
    print(len(items), 'images', out.size)


main()
