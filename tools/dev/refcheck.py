"""Check that every reference to a program string points at the right text after progstr.apply (~5 s)."""
import os, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
import progstr as P, vwf
clean=P.clean_files(); f={t:bytearray(b) for t,b in clean.items()}
heap=vwf.apply(f['PROG'],{t:f[t] for t in P.OVERLAYS}); P.apply(f,clean,heap); heap.verify()
ci=P.images({t:bytearray(b) for t,b in clean.items()}); C={i.tag:i for i in ci}; N={i.tag:i for i in P.images(f)}
refs=P.Refs(ci); rows=P.survey(ci); tl=P.resolved(P.load_tl(),rows); n=bad=0
def s(tag,va):
    i=N['PROG'] if va<0x80190000 else N[tag]; o=i.f(va); return bytes(i.data[o:i.data.index(b'\0',o)])
for r in rows:
    if not r['ui']: continue
    want=P.encode(tl[r['key']]) if r['key'] in tl else r['jp'].encode('cp932')
    code,data,_=refs.of(r['tag'],r['va'])
    got=[N[t].w(a) for t,a in data]
    for t,l,u in code:
        h,w=N[t].w(l),N[t].w(u); lo=w&0xffff; lo=lo if w>>26==0xd else P._s16(lo); got.append(((h&0xffff)<<16)+lo&0xffffffff)
    for t,u in refs.gp_users(r['tag'],r['va']): got.append(P.GP+P._s16(N[t].w(u)&0xffff))
    for g in got:
        n+=1
        if s(r['tag'],g)!=want: bad+=1; print('BAD',r['key'],hex(g),s(r['tag'],g)[:20],want[:20])
print('references checked',n,'bad',bad)
