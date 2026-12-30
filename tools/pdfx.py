import re,zlib,collections
def load(path):
    d=open(path,'rb').read()
    objs={int(m.group(1)):m.group(2) for m in re.finditer(rb'(?<!\d)(\d+) 0 obj\b(.*?)endobj',d,re.S)}
    def stream(n):
        m=re.search(rb'stream\r?\n(.*?)\r?\n?endstream',objs[n],re.S); s=m.group(1)
        return zlib.decompress(s) if b'FlateDecode' in objs[n] else s
    pages=[n for n,o in objs.items() if re.search(rb'/Type\s*/Page(?![s\w])',o)]
    root=[o for o in objs.values() if re.search(rb'/Type\s*/Pages',o)]
    order=[int(x) for o in root for x in re.findall(rb'(\d+) 0 R',re.search(rb'/Kids\s*\[(.*?)\]',o,re.S).group(1))]
    order=[p for p in order if p in pages]
    def deref(b):
        m=re.fullmatch(rb'\s*(\d+) 0 R\s*',b); return objs[int(m.group(1))] if m else b
    def fontmap(n):
        o=objs[n]; base=re.search(rb'/BaseFont\s*/[A-Z]+\+?([^\s/>]*)',o).group(1).decode()
        cmap={}
        t=re.search(rb'/ToUnicode\s+(\d+) 0 R',o)
        if t:
            s=stream(int(t.group(1)))
            for blk in re.findall(rb'beginbfchar(.*?)endbfchar',s,re.S):
                for a,b in re.findall(rb'<(\w+)>\s*<(\w+)>',blk): cmap[int(a,16)]=int(b[:4],16)
            for blk in re.findall(rb'beginbfrange(.*?)endbfrange',s,re.S):
                for a,b,c in re.findall(rb'<(\w+)>\s*<(\w+)>\s*<(\w+)>',blk):
                    for i in range(int(a,16),int(b,16)+1): cmap[i]=int(c[:4],16)+i-int(a,16)
        return base,cmap
    out=[]
    for p in order:
        res=objs[int(re.search(rb'/Resources\s+(\d+) 0 R',objs[p]).group(1))]
        x=int(re.search(rb'/Fm\d+\s+(\d+) 0 R',res).group(1))
        res=objs[int(re.search(rb'/Resources\s+(\d+) 0 R',objs[x]).group(1))]
        fd=re.search(rb'/Font\s*<<(.*?)>>',res,re.S).group(1)
        fonts={a.decode():fontmap(int(b)) for a,b in re.findall(rb'/(\w+)\s+(\d+) 0 R',fd)}
        data=stream(x)
        out.append(interp(data,fonts))
    return out
TOK=re.compile(rb'\((?:\\.|[^\\)])*\)|<[0-9A-Fa-f\s]*>|\[|\]|/[^\s\[\]()<>/]*|[^\s\[\]()<>/]+',re.S)
def mul(a,b):
    return (a[0]*b[0]+a[1]*b[2],a[0]*b[1]+a[1]*b[3],a[2]*b[0]+a[3]*b[2],a[2]*b[1]+a[3]*b[3],a[4]*b[0]+a[5]*b[2]+b[4],a[4]*b[1]+a[5]*b[3]+b[5])
def unesc(s):
    s=s[1:-1]; r=bytearray(); i=0
    E={b'n':10,b'r':13,b't':9,b'b':8,b'f':12}
    while i<len(s):
        c=s[i]
        if c==92:
            i+=1; m=re.match(rb'[0-7]{1,3}',s[i:i+3])
            if m: r.append(int(m.group(0),8)); i+=len(m.group(0)); continue
            r.append(E.get(s[i:i+1],s[i])); i+=1; continue
        r.append(c); i+=1
    return bytes(r)
def interp(data,fonts):
    ctm=(1,0,0,1,0,0); st=[]; args=[]; glyphs=[]; paths=[]; pts=[]; segs=[]; cur=None
    tm=(1,0,0,1,0,0); font=None; size=1; lw=1
    T=lambda x,y:(ctm[0]*x+ctm[2]*y+ctm[4], ctm[1]*x+ctm[3]*y+ctm[5])
    for t in TOK.findall(data):
        if t[:1] in b'(/<[]' or re.fullmatch(rb'[-+]?[\d.]+',t): args.append(t); continue
        op=t.decode('latin1'); n=lambda:[float(a) for a in args]
        if op=='q': st.append((ctm,lw))
        elif op=='Q': ctm,lw=st.pop()
        elif op=='cm': ctm=mul(tuple(n()),ctm)
        elif op=='w': lw=n()[0]*abs(ctm[0])
        elif op=='BT': tm=(1,0,0,1,0,0)
        elif op=='Tm': tm=tuple(n())
        elif op=='Td': v=n(); tm=mul((1,0,0,1,v[0],v[1]),tm)
        elif op=='Tf': font=args[0][1:].decode(); size=float(args[1])
        elif op in('Tj','TJ'):
            for a in args:
                if a[:1]==b'(':
                    for code in unesc(a):
                        M=mul(tm,ctm); base,cmap=fonts[font]
                        glyphs.append((base,cmap.get(code,code),round(M[4],2),round(M[5],2),round(size*M[0],2)))
        elif op in('m','l'):
            v=n(); p=T(*v)
            if op=='l' and cur: segs.append((cur,p))
            cur=p; pts.append(p)
        elif op in('c','v','y'):
            v=n(); ps=[T(v[i],v[i+1]) for i in range(0,len(v),2)]; pts+=ps; cur=ps[-1]; segs.append(None)
        elif op=='re':
            x,y,w,h=n(); pts+= [T(x,y),T(x+w,y+h)]; cur=None
        elif op in('S','f','f*','B','b','s','n'):
            if pts and op!='n':
                xs=[p[0] for p in pts]; ys=[p[1] for p in pts]
                paths.append((op,min(xs),min(ys),max(xs),max(ys),round(lw,2),len(pts),list(pts)))
            pts=[]; cur=None; segs=[]
        args=[]
    return glyphs,paths
