"""play.py OUTDIR 'NAME | STATE | KEYS' ... : play key scripts from save states, each in its own headless DuckStation, all at once
(up to 8; instances of farm.py: own pad, config, GDB port). The current build is injected after loading.

STATE = a name in build/states (without .sav), a path, or boot (clean boot of the disc, nothing injected). KEYS, one screenshot after each unless it starts with '-':
  X confirm (Circle), Z cancel (Cross), S Triangle, A Square, Q/W = L1/R1, E/R = L2/R2, Up Down Left Right, Return, BackSpace
  KEY*N = N times; wN = wait N tenths of a second, then a screenshot (-wN: none); save=NAME = save state to build/states/NAME.sav;
  reboot = clean boot, the memory card stays; card=NAME = keep the memory card as build/states/NAME.mcd
  poke=ADDR:HEX = write bytes to the RAM (tests only: to reach a screen, not to judge one)
  shot=NAME = the screen now as OUTDIR/NAME.png (one frame, 320 x 240)
  turn = end the turn (cursor on the own castle, no window open) and confirm everything until the title bar shows the clan of the start of the script or of the turn (50 s at most)
STATE boot+NAME = clean boot with that memory card in slot 1 (faster than saving in the same script)
A frame like the one before is left out. Writes OUTDIR/NAME.png (sheets of 24 frames, 4 columns, frame number + key).
"""
import os, queue, shutil, signal, subprocess, sys, threading, time
from PIL import Image, ImageDraw
import farm, gdbmem

PAD = {'X': 'Circle', 'Z': 'Cross', 'S': 'Triangle', 'A': 'Square', 'Q': 'L1', 'W': 'R1', 'E': 'L2', 'R': 'R2',
       'Return': 'Start', 'BackSpace': 'Select'}


def save(inst, name):
    d = os.path.join(inst.dir, 'duckstation', 'savestates')
    os.makedirs(d, exist_ok=True)
    look = lambda: {f: os.stat(os.path.join(d, f)).st_mtime_ns for f in os.listdir(d)}
    old = look(); inst.tap('R3', 150)
    for _ in range(80):
        time.sleep(0.1)
        new = [f for f, t in look().items() if old.get(f) != t]
        if new:
            time.sleep(0.5)
            shutil.copy(os.path.join(d, new[0]), os.path.join(farm.ROOT, 'build', 'states', name + '.sav'))
            return
    raise RuntimeError('no state saved')


def card(inst):
    d = os.path.join(inst.dir, 'duckstation', 'memcards')
    return os.path.join(d, 'Nobunaga no Yabou - Shouseiroku [with Power-Up Kit]_1.mcd')


BAR = (105, 8, 178, 26)                     # crest and first word of the title beside the date (the own clan; castle or unit)


def poke(inst, spec):
    a, h = spec.split(':')
    g = gdbmem.G(int(inst.env['NB7_GDB']))
    try:
        assert g.cmd('M%x,%x:%s' % (int(a, 16), len(h) // 2, h)) == 'OK'
    finally:
        g.resume()


def turn(inst, frames):
    inst.tap('Cross', 90); time.sleep(0.6); inst.tap('Circle', 90); time.sleep(0.4)     # at the usual speed
    inst.press('down', 'FF')
    try:
        run_turn(inst, frames)
    finally:
        inst.press('up', 'FF')


def run_turn(inst, frames):
    home, away, end = {f.crop(BAR).tobytes() for f in (frames[-1][1], frames[0][1])}, False, time.time() + 50
    begun = time.time() + 10
    while time.time() < end:
        time.sleep(0.2)
        im = inst.shot(); bar = im.crop(BAR).tobytes()
        if away and bar in home:
            return frames.append(('turn', im))
        if bar not in home:                        # other clans' titles only change the bar: keep the frames with a window
            away = True
            if im.crop((0, 30, 320, 240)).tobytes() != frames[-1][1].crop((0, 30, 320, 240)).tobytes():
                frames.append(('turn', im))
        elif time.time() > begun and not away:
            break
        inst.tap('Circle', 25)
    frames.append(('turn failed', im))
    raise RuntimeError('the turn did not come back')


def sheets(name, frames, out):
    for p in range(0, len(frames), 24):
        part = frames[p:p + 24]
        s = Image.new('RGB', (1280, 240 * ((len(part) + 3) // 4)))
        for i, (k, im) in enumerate(part):
            x, y = i % 4 * 320, i // 4 * 240
            s.paste(im, (x, y)); ImageDraw.Draw(s).text((x + 2, y + 228), '%d %s' % (p + i, k), fill=(255, 255, 0))
        s.save(os.path.join(out, name + ' bcdefgh'[p // 24].strip() + '.png'))


def play(inst, name, state, keys, out):
    if state.startswith('boot+'):
        os.makedirs(os.path.dirname(card(inst)), exist_ok=True)
        shutil.copy(os.path.join(farm.ROOT, 'build', 'states', state[5:] + '.mcd'), card(inst))
        state = 'boot'
    path = None if state == 'boot' else state if os.path.exists(state) else os.path.join(farm.ROOT, 'build', 'states', state + '.sav')
    inst.start(path)
    time.sleep(0.6)
    frames = [('start', inst.shot())]
    try:
        for tok in keys.split():
            quiet, tok = tok.startswith('-'), tok.lstrip('-')
            if tok.startswith('save='):
                save(inst, tok[5:]); continue
            if tok.startswith('poke='):
                poke(inst, tok[5:]); continue
            if tok.startswith('shot='):
                inst.shot().save(os.path.join(out, tok[5:] + '.png')); continue
            if tok == 'turn':
                turn(inst, frames); continue
            if tok.startswith('card='):
                shutil.copy(card(inst), os.path.join(farm.ROOT, 'build', 'states', tok[5:] + '.mcd')); continue
            if tok == 'reboot':                    # clean boot with the memory card this script has written
                inst.start(None); continue
            key, _, n = tok.partition('*')
            for _ in range(int(n or 1)):
                if key[0] == 'w' and key[1:].isdigit():
                    time.sleep(int(key[1:]) / 10)
                else:
                    inst.tap(PAD.get(key, key), 90); time.sleep(0.3)
                if not quiet:
                    im = inst.shot()
                    if im.tobytes() != frames[-1][1].tobytes():
                        frames.append((key, im))
    finally:
        sheets(name, frames, out)
    return '%s: %d frames' % (name, len(frames))


def main():
    out, todo = sys.argv[1], queue.Queue()
    signal.signal(signal.SIGTERM, lambda *a: sys.exit('terminated'))      # timeout: still stop the emulators
    for spec in sys.argv[2:]:
        todo.put([p.strip() for p in spec.split('|')])
    if subprocess.run(['pgrep', '-x', 'AppRun'], capture_output=True).stdout:
        sys.exit('a DuckStation is running already: the pads would reach it (pgrep -a AppRun)')
    os.makedirs(out, exist_ok=True)
    insts = [farm.Instance(k) for k in range(min(8, todo.qsize()))]

    def work(inst):
        while True:
            try:
                name, state, keys = todo.get_nowait()
            except queue.Empty:
                return
            try:
                print(play(inst, name, state, keys, out), flush=True)
            except Exception as e:
                print('%s: FAILED %r' % (name, e), flush=True)
    ts = [threading.Thread(target=work, args=(i,), daemon=True) for i in insts]
    try:
        for t in ts: t.start()
        for t in ts: t.join()
    finally:
        cs = [threading.Thread(target=i.close) for i in insts]
        for c in cs: c.start()
        for c in cs: c.join()


if __name__ == '__main__':
    main()
