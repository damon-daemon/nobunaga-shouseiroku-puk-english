"""Put a new build's program changes and messages into a running (state-loaded) headless DuckStation.

A save state holds the RAM of the build it was taken on. This halts the CPU (GDB connect; reconnected
until pc and ra are outside the message interpreter and the text renderer), writes every program word the
build changes (vs the clean disc, and vs the build injected last: build/inject_last/), rewrites the
resident message block 0 and forgets the loaded message block, so the next message is read from the disc.
The state must point at the new image (statedisc.py) or the block tables will not match the file.
The overlay in RAM (0x80190000, known by its header) gets the words the build changes vs the clean disc.
After a fresh boot of an older build, delete build/inject_last/.

usage: .venv/bin/python tools/emu/inject.py [built_track01.bin]
"""
import os, struct, sys, time

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import iso, msgfile, progstr, setup
import gdbmem

BUILT = os.path.join(setup.ROOT, 'build', setup.STEM + '_en_track01.bin')
LAST = os.environ.get('NB7_LAST') or os.path.join(setup.ROOT, 'build', 'inject_last')
BASE, FOFF = 0x80010000, 0x800
BUSY = [(0x80014200, 0x80014480), (0x80031AFC, 0x80032890), (0x80044500, 0x80045B40),   # text renderer; message code
        (0x800BC9EC, 0x800CC8BC)]                              # our code (tools/vwf.py)
BLOCK0, CURRENT = 0x8014C218, 0x800DFA90 - 0x5D74              # resident block 0; u32 number of the loaded block


def load(path):
    """(program, message block 0) of an image."""
    d = iso.Disc(path)
    recs = d.records()
    exe = d.file(iso.EXE_NAME, recs)
    blocks = msgfile.parse([d.file(n, recs) for n in msgfile.NAMES], exe)
    return exe[FOFF:], msgfile.build_block(blocks[0])


def diff(old, new):
    """[(a, b)] word-aligned byte ranges where new differs from old, widened to whole strings."""
    old += bytes(max(0, len(new) - len(old)))
    runs, i = [], 0
    while i < len(new):
        if old[i:i + 4] == new[i:i + 4]:
            i += 4
            continue
        j = i
        while i >= 4 and 0 not in new[i - 4:i] and (not runs or i - 4 >= runs[-1][1]):
            i -= 4
        while j < len(new) and (new[j:j + 4] != old[j:j + 4] or 0 not in new[j - 4:j]):
            j += 4
        runs.append((i, min(j, len(new))))
        i = j
    return runs


def write(g, addr, data):
    for k in range(0, len(data), 0x200):
        chunk = data[k:k + 0x200]
        assert g.cmd('M%x,%x:%s' % (addr + k, len(chunk), chunk.hex())) == 'OK'


def halt():
    for _ in range(50):
        g = gdbmem.G()
        r = gdbmem.regs(g)
        if not any(lo <= r[k] < hi for k in ('pc', 'r31') for lo, hi in BUSY):
            return g
        g.resume()
        time.sleep(0.05)
    sys.exit('CPU stays in the text code')


def overlay(g, path):
    """Write the build's changes into the overlay that is in RAM; returns its name."""
    head = g.read(progstr.OVL_BASE, 0x40)
    a, b = (progstr.disc_files(iso.Disc(p)) for p in (setup.CLEAN, path))
    for t in progstr.OVERLAYS:
        if a[t][:0x40] == head:
            for i, j in diff(a[t], b[t]):
                write(g, progstr.OVL_BASE + i, b[t][i:j])
            return t


def main():
    path = sys.argv[1] if len(sys.argv) > 1 else BUILT
    new, blk0 = load(path)
    runs = set(diff(load(setup.CLEAN)[0], new))
    last = os.path.join(LAST, 'PROG')
    if os.path.exists(last):
        runs |= set(diff(open(last, 'rb').read(), new))
    g = halt()
    for a, b in sorted(runs):
        write(g, BASE + a, new[a:b])
    ovl = overlay(g, path)
    write(g, BLOCK0, blk0)
    write(g, CURRENT, struct.pack('<I', 0xFFFFFFFF))
    g.resume()
    os.makedirs(LAST, exist_ok=True)
    open(last, 'wb').write(new)
    print('injected %d runs, %d bytes + message block 0, overlay %s' % (len(runs), sum(b - a for a, b in runs), ovl))


if __name__ == '__main__':
    main()
