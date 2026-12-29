"""namecheck.py [BLOCK...]: officers whose full Japanese name stands in a message but whose English name (given or family) does not."""
import os, re, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import text, tl
T = tl.load_tls()
off = {}
for b in range(2, 14):
    for k, t in tl.jp_block(b).items():
        if k[0] % 2 == 0 and T[b].get(k):
            j = text.seg_str(t).split()[0]
            off.setdefault(j, set()).add(' '.join(T[b][k].split()[:-1]))
norm = lambda s: s.replace('\\n', '').replace('・', '')
for b in ([int(x) for x in sys.argv[1:]] or sorted(T)):
    for k, t in tl.jp_block(b).items():
        e = T.get(b, {}).get(k)
        if not e or e == '~' or (b in range(2, 14) and k[0] % 2 == 0): continue
        s = norm(text.seg_str(t))
        for j, ens in off.items():
            if len(j) > 2 and j in s and not any(w in e for n in ens for w in n.split()[-1:]):
                print('%d.%d %s = %s\n   %s\n   => %s' % (*k, j, '/'.join(ens), s, e))
