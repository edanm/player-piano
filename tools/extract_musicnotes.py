#!/usr/bin/env python3
"""Turn a vector (Musicnotes) piano PDF into Player Piano piece data.

usage: extract_musicnotes.py score.pdf config.json out.json [--overlay dir]

Noteheads, clefs, accidentals and barlines are read from the PDF drawing
commands, so pitches and highlight positions are exact. Rhythm is inferred from
horizontal spacing. The score images are the PDF pages cropped into systems.
config.json carries what is drawn as text: octave lines, key changes, meters.
"""
import base64, collections, json, os, subprocess, sys, tempfile
from pdfx import load

GS_DPI = 130                     # resolution of the embedded system images
NAMES = 'CDEFGAB'
SEMI = [0, 2, 4, 5, 7, 9, 11]
FLATS, SHARPS = 'BEADGCF', 'FCGDAEB'


def systems_of(paths):
    ys = sorted({q[2] for q in paths
                 if q[0] == 'S' and q[4] == q[2] and q[3] - q[1] > 600}, reverse=True)
    staves = []
    for i in range(0, len(ys) - 4, 5):
        staves.append((ys[i + 4], ys[i]))          # (bottom, top)
    return [(staves[i], staves[i + 1]) for i in range(0, len(staves), 2)]


def main(pdf, cfg_path, out, overlay=None):
    cfg = json.load(open(cfg_path))
    pages = load(pdf)
    tmp = tempfile.mkdtemp()
    subprocess.run(['gs', '-q', '-dSAFER', '-dBATCH', '-dNOPAUSE', '-sDEVICE=pnggray',
                    f'-r{GS_DPI}', '-dTextAlphaBits=4', '-dGraphicsAlphaBits=4',
                    f'-sOutputFile={tmp}/p%d.png', pdf], check=True)
    px = GS_DPI / 72 * 612 / 1275                  # image pixels per drawing unit

    systems, events = [], []
    bar = 1
    key = cfg['key']                               # negative = flats
    carry = None                                   # measure split over systems
    for pi, (glyphs, paths) in enumerate(pages):
        music = [(chr(u), x, y, s) for f, u, x, y, s in glyphs if 'Doremi' in f]
        sysl = systems_of(paths)
        for si, (tre, bas) in enumerate(sysl):
            mid = (tre[0] + bas[1]) / 2
            sp = (tre[1] - tre[0]) / 4
            hi = (sysl[si - 1][1][0] + tre[1]) / 2 if si else tre[1] + 75
            lo = (bas[0] + sysl[si + 1][0][1]) / 2 if si + 1 < len(sysl) else bas[0] - 75
            mine = [g for g in music if lo < g[2] <= hi]
            left = min(q[1] for q in paths
                       if q[0] == 'S' and q[4] == q[2] == tre[1] and q[3] - q[1] > 600)
            right = max(q[3] for q in paths
                        if q[0] == 'S' and q[4] == q[2] == tre[1] and q[3] - q[1] > 600)

            # barlines reach exactly from a staff top line to a staff bottom line
            bars = sorted({round(q[1]) for q in paths
                           if abs(q[3] - q[1]) < .5 and q[1] > left + 40
                           and q[5] > 15 and abs(q[4] - tre[1]) < 1.5
                           and (abs(q[2] - tre[0]) < 1.5 or abs(q[2] - bas[0]) < 1.5)})
            merged = []
            for x in bars:
                if merged and x - merged[-1] < 14:
                    merged[-1] = x
                else:
                    merged.append(x)
            bars = merged

            def staff_of(x, y):
                if y >= tre[0] - sp * .75:
                    return 0
                if y <= bas[1] + sp * .75:
                    return 1
                ledgers = [q for q in paths if q[0] == 'S' and q[4] == q[2]
                           and 15 < q[3] - q[1] < 45 and q[1] - 3 <= x + 6 <= q[3] + 3]
                t = any(abs(q[2] - (tre[0] - sp)) < 1 for q in ledgers)
                b = any(abs(q[2] - (bas[1] + sp)) < 1 for q in ledgers)
                if t != b:
                    return 0 if t else 1
                return 0 if y > mid else 1

            clefs = {0: [(0, 'G')], 1: [(0, 'F')]}
            keyend = min((x for c, x, y, s in mine if c in 'GF' and s > 35), default=left) + 55
            heads, rests, accs = [], [], []
            for c, x, y, s in mine:
                if c in 'GF' and s > 20:
                    st = 0 if abs(y - tre[0]) < abs(y - bas[0]) else 1
                    clefs[st].append((x, c))
            for c, x, y, s in mine:
                if c in 'Ïú':
                    heads.append(dict(x=x, y=y, small=s < 35, st=staff_of(x, y)))
                elif c in 'êÎîÿ':
                    rests.append(dict(x=x, y=y))
                elif c in 'bn#' and not (c == 'b' and x < keyend):
                    accs.append(dict(c=c, x=x, y=y, st=staff_of(x, y)))

            def step_of(st, y):
                return round((y - (tre if st == 0 else bas)[0]) / (sp / 2))

            def clef_at(st, x):
                return max(c for c in clefs[st] if c[0] <= x)[1]

            for h in heads:
                h['step'] = step_of(h['st'], h['y'])
                h['dia'] = h['step'] + (30 if clef_at(h['st'], h['x']) == 'G' else 18)

            sysno = len(systems)
            top = max([g[2] for g in mine] + [tre[1]]) + 20
            bottom = min([g[2] for g in mine] + [bas[0]]) - 24
            top, bottom = min(top, hi + 12), max(bottom, lo - 12)
            box = (left - 14, top, right + 8, bottom)
            systems.append(dict(page=pi + 1, row=si, box=box))

            edges = [left] + bars
            if not bars or right - bars[-1] > 30:
                edges.append(right)
            for mi in range(len(edges) - 1):
                x0, x1 = edges[mi], edges[mi + 1]
                closed = x1 in bars
                m = [h for h in heads if x0 <= h['x'] < x1]
                r = [h for h in rests if x0 <= h['x'] < x1]
                part = dict(sys=sysno, heads=m, rests=r, x0=x0, x1=x1, key=None,
                            accs=[a for a in accs if x0 <= a['x'] < x1])
                if carry is None:
                    carry = []
                if m or r:
                    carry.append(part)
                if closed and carry:
                    key = cfg.get('keyChanges', {}).get(str(bar), key)
                    emit(events, carry, bar, key, cfg)
                    carry = None
                    bar += 1
    if carry:
        emit(events, carry, bar, key, cfg)

    spell_and_tie(events, pages, systems, cfg)

    # crop each system out of its page image
    out_systems = []
    for i, s in enumerate(systems):
        x0, top, x1, bottom = s['box']
        w, h = int((x1 - x0) * px), int((top - bottom) * px)
        ox, oy = int(x0 * px), int((1650 - top) * px)
        ps = f'{tmp}/s{i}.png'
        crop(f"{tmp}/p{s['page']}.png", ps, ox, oy, w, h)
        data = base64.b64encode(open(ps, 'rb').read()).decode()
        out_systems.append(dict(w=w, h=h, img='data:image/png;base64,' + data))
        s['ox'], s['oy'] = ox, oy

    ev = []
    for e in events:
        s = systems[e['sys']]
        notes = []
        for n in e['notes']:
            notes.append(dict(m=n['midi'], n=n['name'], h=n['st'],
                              x=round((n['x'] + 6) * px - s['ox'], 1),
                              y=round((1650 - n['y']) * px - s['oy'], 1),
                              **({'t': 1} if n.get('tied') else {})))
        ev.append(dict(bar=e['bar'], b=round(e['beat'], 4), sys=e['sys'], notes=notes,
                       **({'g': 1} if e.get('grace') else {})))
    meters = cfg.get('meters', {})
    bars_len = [meters.get(str(i), 4) for i in range(1, max(e['bar'] for e in ev) + 1)]
    piece = dict(id=cfg['id'], title=cfg['title'], composer=cfg['composer'], tempo=cfg['tempo'],
                 r=round(5.9 * px, 1), barLen=bars_len, tempos=cfg.get('tempos', []),
                 sections=cfg.get('sections', []), systems=out_systems, events=ev)
    json.dump(piece, open(out, 'w'), separators=(',', ':'))
    print(f'{len(bars_len)} bars, {len(ev)} steps, {sum(len(e["notes"]) for e in ev)} notes, '
          f'{len(out_systems)} systems, {os.path.getsize(out) // 1024} KB')
    if overlay:
        write_overlay(overlay, piece)


def emit(events, parts, bar, key, cfg):
    """Name the notes of one measure and give each column a beat position."""
    length = cfg.get('meters', {}).get(str(bar), 4)
    state = {}                                     # (staff, diatonic) -> alteration
    cols = []
    for part in parts:
        items = sorted(
            [('h', h['x'], h) for h in part['heads']] + [('r', r['x'], r) for r in part['rests']],
            key=lambda t: t[1])
        group = []
        for it in items:
            small = it[0] == 'h' and it[2]['small']
            if group and it[1] - group[0][1] < cfg.get('cluster', 11) and small == group[0][3]:
                group.append(it + (small,))
            else:
                group = [it + (small,)]
                cols.append(dict(sys=part['sys'], x=it[1], items=group, part=part))
    for c in cols:
        for kind, x, h, small in c['items']:
            if kind != 'h':
                continue
            # an accidental sits just left of its note at the same height
            near = [a for a in c['part']['accs']
                    if a['st'] == h['st'] and abs(a['y'] - h['y']) < 2.5 and 0 < h['x'] - a['x'] < 34]
            k = (h['st'], h['dia'])
            if near:
                state[k] = {'b': -1, 'n': 0, '#': 1}[max(near, key=lambda a: a['x'])['c']]
            letter = h['dia'] % 7
            default = (-1 if key < 0 and NAMES[letter] in FLATS[:-key]
                       else 1 if key > 0 and NAMES[letter] in SHARPS[:key] else 0)
            alt = state.get(k, default)
            h['alt'] = alt
    # rhythm: the normal gap between columns is one slot, longer gaps are multiples
    main = [c for c in cols if not c['items'][0][3]]
    gaps = []
    for a, b in zip(main, main[1:]):
        if a['sys'] == b['sys']:
            gaps.append(b['x'] - a['x'])
    unit = sorted(gaps)[len(gaps) // 2] if gaps else 1
    durs = []
    for i, c in enumerate(main):
        if i + 1 < len(main) and main[i + 1]['sys'] == c['sys']:
            gap = main[i + 1]['x'] - c['x']
        else:
            gap = c['part']['x1'] - c['x']
        durs.append(max(1, round(gap / unit)) if gap < unit * 8 else 1)
    total = sum(durs) or 1
    t = 0
    for c, d in zip(main, durs):
        c['beat'] = t * length / total
        t += d
    for i, c in enumerate(cols):
        if 'beat' not in c:
            nxt = next((d for d in cols[i:] if 'beat' in d), None)
            k = sum(1 for d in cols[i:] if 'beat' not in d and d is not c)
            c['beat'] = (nxt['beat'] if nxt else length) - 0.08 * (k + 1)
            c['grace'] = True
    for c in cols:
        notes = [h for kind, x, h, small in c['items'] if kind == 'h']
        if notes:
            events.append(dict(bar=bar, beat=c['beat'], sys=c['sys'], notes=notes,
                               grace=c.get('grace')))


def spell_and_tie(events, pages, systems, cfg):
    """Apply octave lines, spell the notes, and mark the far end of each tie."""
    for e in events:
        page, row = systems[e['sys']]['page'], systems[e['sys']]['row']
        for h in e['notes']:
            shift = 0
            for o in cfg.get('octaves', []):
                if (o['page'] == page and o['row'] == row and o['staff'] == h['st']
                        and o['x0'] <= h['x'] <= o['x1']):
                    shift = o['shift']
            letter = h['dia'] % 7
            octave = h['dia'] // 7 + shift
            h['midi'] = 12 * (octave + 1) + SEMI[letter] + h['alt']
            h['name'] = NAMES[letter] + {-1: '♭', 0: '', 1: '♯', -2: '𝄫', 2: '𝄪'}[h['alt']] + str(octave)
    # Ties: curves whose two ends sit on two heads at the same staff position.
    by_sys = collections.defaultdict(list)
    for e in events:
        by_sys[e['sys']].extend((e, h) for h in e['notes'])
    for si, s in enumerate(systems):
        glyphs, paths = pages[s['page'] - 1]
        x0, top, x1, bottom = s['box']
        for q in paths:
            op, ax, ay, bx, by, lw, n, pts = q
            if op not in ('f', 'f*') or bx - ax < 8 or not (bottom < ay < top) or by - ay < 2:
                continue
            L = min(pts, key=lambda p: p[0])
            R = max(pts, key=lambda p: p[0])
            if abs(L[1] - R[1]) > 2 or n < 6:
                continue
            here = by_sys[si]
            end = [(e, h) for e, h in here if -4 < h['x'] - R[0] + 4 < 16 and abs(h['y'] - R[1]) < 9]
            start = [(e, h) for e, h in here if -4 < L[0] - h['x'] - 8 < 16 and abs(h['y'] - L[1]) < 9]
            for e, h in end:
                if any(k['midi'] == h['midi'] and f is not e for f, k in start):
                    h['tied'] = True
                elif not start and L[0] < x0 + 120:      # tie arriving from the previous system
                    prev = by_sys[si - 1]
                    if prev and any(k['midi'] == h['midi'] for f, k in prev[-4:]):
                        h['tied'] = True


def crop(src, dst, x, y, w, h):
    """Crop a grayscale PNG (stdlib only)."""
    import struct, zlib
    d = open(src, 'rb').read()
    W, H, depth, colour = struct.unpack('>IIBB', d[16:26])
    assert depth == 8 and colour == 0
    idat, i = b'', 8
    while i < len(d):
        n = struct.unpack('>I', d[i:i + 4])[0]
        if d[i + 4:i + 8] == b'IDAT':
            idat += d[i + 8:i + 8 + n]
        i += 12 + n
    raw = zlib.decompress(idat)
    rows, prev = [], bytearray(W)
    for r in range(H):
        f, line = raw[r * (W + 1)], bytearray(raw[r * (W + 1) + 1:(r + 1) * (W + 1)])
        for c in range(W):
            a = line[c - 1] if c else 0
            b, cc = prev[c], prev[c - 1] if c else 0
            if f == 1:
                line[c] = (line[c] + a) & 255
            elif f == 2:
                line[c] = (line[c] + b) & 255
            elif f == 3:
                line[c] = (line[c] + (a + b) // 2) & 255
            elif f == 4:
                p = a + b - cc
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - cc)
                line[c] = (line[c] + (a if pa <= pb and pa <= pc else b if pb <= pc else cc)) & 255
        rows.append(line)
        prev = line
    body = bytearray()
    for r in range(y, y + h):
        body.append(0)
        row = rows[r][x:x + w] if 0 <= r < H else b''
        body += bytes(row) + b'\xff' * (w - len(row))

    def chunk(t, c):
        return struct.pack('>I', len(c)) + t + c + struct.pack('>I', zlib.crc32(t + c))
    open(dst, 'wb').write(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>IIBBBBB', w, h, 8, 0, 0, 0, 0))
                          + chunk(b'IDAT', zlib.compress(bytes(body), 9)) + chunk(b'IEND', b''))


def write_overlay(d, piece):
    os.makedirs(d, exist_ok=True)
    html = ['<body style="margin:0;background:#fff;font:9px sans-serif">']
    for i, s in enumerate(piece['systems']):
        html.append(f'<div id="s{i}" style="position:relative;width:{s["w"]}px;height:{s["h"]}px;margin-bottom:8px">'
                    f'<img src="{s["img"]}">')
        for e in piece['events']:
            if e['sys'] != i:
                continue
            for n in e['notes']:
                col = '#999' if n.get('t') else '#d00' if n['h'] == 0 else '#06c'
                html.append(f'<b style="position:absolute;left:{n["x"] + 4}px;top:{n["y"] - 6}px;color:{col}">{n["n"]}</b>')
            html.append(f'<i style="position:absolute;left:{e["notes"][0]["x"] - 4}px;bottom:0;color:#080;font-size:8px">'
                        f'{e["bar"]}:{e["b"]:.2g}</i>')
        html.append('</div>')
    open(f'{d}/index.html', 'w').write('<meta charset="utf-8">' + ''.join(html))


if __name__ == '__main__':
    args = sys.argv[1:]
    overlay = None
    if '--overlay' in args:
        i = args.index('--overlay')
        overlay = args[i + 1]
        del args[i:i + 2]
    main(*args, overlay=overlay)
