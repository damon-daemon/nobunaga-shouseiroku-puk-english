"""pairs.py BLOCK [step] [offset]: every step-th segment, Japanese => English (review sample)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import text, tl
b, step, off = [int(x) for x in sys.argv[1:]] + [1, 0][len(sys.argv) - 2:]
en = tl.load_tls().get(b, {})
for i, (k, t) in enumerate(tl.jp_block(b).items()):
    if i % step == off and en.get(k, '~') != '~':
        print('%d.%d %s\n   => %s' % (*k, text.seg_str(t), en[k]))
