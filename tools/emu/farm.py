"""farm.py OUTDIR CHAPTER:LESSON[-LESSON][,...] [pages] [jobs] (e.g. 1:1-12 or 2:10,5:6-8) : page through tutorial lessons in several headless DuckStations at once.

Each instance is isolated: own pad (vpad socket nb7-vpad-K.sock, SDL-K), own config dir build/dshK, own GDB port 2350+K.
A lesson starts from build/states/tutorial_menu.sav with the current build injected (as lesson.sh), taps through its pages with
one screenshot each, and stops at `pages`, at the menu, at the first page of another lesson of this run, or when nothing moves.
Writes OUTDIR/C-LL.png (contact sheet, 4 columns) and OUTDIR/C-LL/NNN.png (frames). Stops only the processes it started.
Do not run it beside headless.sh: that pad would be SDL-0 of these instances too.
"""
import glob, os, queue, re, shutil, signal, subprocess, sys, threading, time
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))
RT = os.environ['XDG_RUNTIME_DIR']
PY = os.path.join(ROOT, '.venv', 'bin', 'python')
APP = os.path.expanduser('~/.local/bin/DuckStation-x64.AppImage')
CUE = os.path.join(ROOT, 'build', 'nobunaga_shouseiroku_puk_en.cue')
STATE = os.path.join(ROOT, 'build', 'states', 'tutorial_menu.sav')
sys.path.insert(0, HERE)
import vpad

SPEED = 2                                   # emulated speed; the waits below are for this speed
LOCK, FIRST = threading.Lock(), {}
INJECT = threading.Semaphore(3)


class Instance:
    def __init__(self, k):
        self.k, self.proc = k, None
        self.dir = os.path.join(ROOT, 'build', 'dsh%d' % k)
        self.sock = os.path.join(RT, 'nb7-vpad-%d.sock' % k)
        self.env = dict(os.environ, NB7_VPAD=self.sock, NB7_GDB=str(2350 + k), NB7_LAST=os.path.join(self.dir, 'inject_last'))
        subprocess.run([PY, os.path.join(HERE, 'datapath.py'), self.dir, 'SDL-%d' % k], check=True, stdout=subprocess.DEVNULL)
        ini = os.path.join(self.dir, 'duckstation', 'settings.ini')
        t = open(ini, encoding='utf-8').read()
        open(ini, 'w', encoding='utf-8').write(re.sub(r'(?m)^GDBServerPort = .*', 'GDBServerPort = %d' % (2350 + k),
                                                   re.sub(r'(?m)^EmulationSpeed = .*', 'EmulationSpeed = %d' % SPEED, t)))
        self.pad = subprocess.Popen([PY, os.path.join(HERE, 'vpad.py'), 'serve'], env=self.env)
        while not os.path.exists(self.sock):
            time.sleep(0.05)

    def start(self, state=STATE):
        self.stop()
        shutil.rmtree(self.env['NB7_LAST'], ignore_errors=True)
        env = dict(self.env, XDG_CONFIG_HOME=self.dir, QT_QPA_PLATFORM='xcb')
        env.pop('WAYLAND_DISPLAY', None)
        self.proc = subprocess.Popen(['gamescope', '--backend', 'headless', '-W', '640', '-H', '480', '--', APP, '-batch', '-fastboot',
                                      '-nogui', *(['-statefile', state] if state else []), '--', CUE], env=env, start_new_session=True,
                                     stdout=open(os.path.join(self.dir, 'headless.log'), 'w'), stderr=subprocess.STDOUT)
        if not state:                          # clean boot: everything comes from the disc
            return time.sleep(5)
        for _ in range(40):
            time.sleep(0.5)
            with INJECT:
                r = subprocess.run([PY, os.path.join(HERE, 'inject.py')], env=self.env, capture_output=True, text=True)
            if r.returncode == 0:
                return
        raise RuntimeError('no injection: ' + r.stderr[-300:])

    def stop(self):
        if self.proc:
            for s in (signal.SIGTERM, signal.SIGKILL):
                try:
                    os.killpg(self.proc.pid, s)
                except ProcessLookupError:
                    break
                time.sleep(1)
            self.proc.wait(); self.proc = None

    def close(self):
        self.stop()
        try:
            self.press('stop')
        except OSError:                        # the pad is gone already (terminated with us)
            self.pad.kill()
        self.pad.wait()

    def press(self, *words):
        s = vpad.socket.socket(vpad.socket.AF_UNIX, vpad.socket.SOCK_STREAM)
        s.connect(self.sock); s.sendall(' '.join(words).encode()); s.recv(64); s.close()

    def tap(self, b, ms=120):
        self.press('hold', b, str(ms))

    def shot(self):
        d = os.path.join(self.dir, 'duckstation', 'screenshots')
        old = set(os.listdir(d))
        self.tap('L3', 60)
        for _ in range(60):
            for f in set(os.listdir(d)) - old:
                try:
                    im = Image.open(os.path.join(d, f)).convert('RGB')
                    os.remove(os.path.join(d, f))
                    return im
                except OSError:
                    pass
            time.sleep(0.05)
        raise RuntimeError('no screenshot')


def words(im):
    """The text of the portrait window (without the blinking page cursor)."""
    return im.crop((84, 90, 270, 138)).tobytes()


def lesson(inst, ch, n, pages, out):
    inst.start()
    time.sleep(0.8)
    for _ in range(ch - 1):
        inst.tap('Down'); time.sleep(0.25)
    inst.tap('Circle'); time.sleep(1.5)
    for _ in range(n - 1):
        inst.tap('Down'); time.sleep(0.25)
    menu = inst.shot()
    head = menu.crop((0, 0, 320, 30)).tobytes()
    inst.tap('Circle'); time.sleep(2.5)
    frames, why, same = [menu, inst.shot()], 'page limit', 0
    with LOCK:
        FIRST[ch, n] = words(frames[1])
    while len(frames) < pages:
        inst.tap('Circle', 25); time.sleep(0.25)
        im = inst.shot(); b = im.tobytes()
        with LOCK:
            hit = [k for k, v in FIRST.items() if k != (ch, n) and v == words(im)]
        if hit:
            why = 'reached lesson %d-%d' % hit[0]; break
        if im.crop((0, 0, 320, 30)).tobytes() == head:
            why = 'menu'; break
        same = same + 1 if b == frames[-1].tobytes() else 0
        if same >= 25:
            why = 'nothing moves'; break
        if not same:
            frames.append(im)
    name = '%d-%02d' % (ch, n)
    d = os.path.join(out, name); shutil.rmtree(d, ignore_errors=True); os.makedirs(d)
    for i, im in enumerate(frames):
        im.save(os.path.join(d, '%03d.png' % i))
    for p in range(0, len(frames), 32):                       # sheets of 32 frames: C-LL.png, C-LLb.png ...
        part = frames[p:p + 32]
        s = Image.new('RGB', (1280, 240 * ((len(part) + 3) // 4)))
        for i, im in enumerate(part):
            s.paste(im, (i % 4 * 320, i // 4 * 240))
        s.save(os.path.join(out, name + ' bcdefgh'[p // 32].strip() + '.png'))
    return '%s: %d frames, %s' % (name, len(frames), why)


def main():
    out = sys.argv[1]
    pages = int(sys.argv[3]) if len(sys.argv) > 3 else 60
    todo = queue.Queue()
    for spec in sys.argv[2].split(','):
        ch, _, rng = spec.partition(':')
        for n in range(int(rng.split('-')[0]), int(rng.split('-')[-1]) + 1):
            todo.put((int(ch), n))
    jobs = min(int(sys.argv[4]) if len(sys.argv) > 4 else 8, todo.qsize())
    if subprocess.run(['pgrep', '-x', 'AppRun'], capture_output=True).stdout:
        sys.exit('a DuckStation is running already: the pads would reach it (pgrep -a AppRun)')
    os.makedirs(out, exist_ok=True)
    insts = [Instance(k) for k in range(jobs)]          # all pads exist before the first emulator looks for them

    def work(inst):
        while True:
            try:
                ch, n = todo.get_nowait()
            except queue.Empty:
                return
            try:
                print(lesson(inst, ch, n, pages, out), flush=True)
            except Exception as e:
                print('%d-%02d: FAILED %r' % (ch, n, e), flush=True)
    ts = [threading.Thread(target=work, args=(i,)) for i in insts]
    try:
        for t in ts: t.start()
        for t in ts: t.join()
    finally:
        for i in insts: i.close()


if __name__ == '__main__':
    main()
