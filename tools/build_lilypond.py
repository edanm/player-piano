#!/usr/bin/env python3
"""Turn a LilyPond piano score into Player Piano piece data.

usage: build_lilypond.py score.ly config.json out.json

LilyPond engraves one system per page as SVG; collect.ily tags each notehead
with an id and records its pitch and moment, so highlighting is exact.
"""
import collections, glob, json, os, re, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
NAMES = 'CDEFGAB'


def drop_block(s, name):
    """Remove a top-level `\name { ... }` block, matching braces."""
    m = re.search(r'^\\%s\s*\{' % name, s, flags=re.M)
    if not m:
        return s
    depth, i = 0, m.end() - 1
    while True:
        depth += {'{': 1, '}': -1}.get(s[i], 0)
        i += 1
        if not depth:
            return s[:m.start()] + s[i:]


def prepare(src, cfg):
    s = src
    # our own layout: no header, narrow lines, one system per page
    s = drop_block(drop_block(s, 'paper'), 'header')
    paper = ('\\paper {\n  indent = 0\n  max-systems-per-page = 1\n  ragged-bottom = ##t\n'
             f'  ragged-right = ##f\n  paper-width = {cfg.get("width", 140)}\\mm\n  paper-height = {cfg.get("height", 120)}\\mm\n'
             '  top-margin = 12\\mm\n  bottom-margin = 2\\mm\n  left-margin = 4\\mm\n  right-margin = 2\\mm\n'
             '  print-page-number = ##f\n  oddFooterMarkup = ##f\n  oddHeaderMarkup = ##f\n'
             '  evenHeaderMarkup = ##f\n  evenFooterMarkup = ##f\n}\n\\header { tagline = ##f }\n\n')
    s = s.replace('\\include "articulate.ly"', '')
    s = re.sub(r'(\\version "[^"]+"\n)', lambda m: m.group(1) + f'\\include "{HERE}/collect.ily"\n' + paper, s, count=1)
    s = re.sub(r'set-global-staff-size \d+', f'set-global-staff-size {cfg.get("staffSize", 18)}', s)
    s = re.sub(r'breaks = \{.*?\n\}\n', 'breaks = { }\n', s, flags=re.S)
    s = s.replace('\\break', '').replace('\\noBreak', '')
    if '% generate midi' in s:
        s = s[:s.index('% generate midi')]
    s = re.sub(r'\\midi\s*\{\s*\}', '', s)
    s = re.sub(r'#\(ly:make-moment (\d+) (\d+) 0 0\)', r'#\1/\2', s)     # 2.19 tempo syntax
    return s.replace('\\layout {', '\\layout {\n    \\context { \\Voice \\consists #pp-engraver }', 1)


def main(src, cfg_path, out):
    cfg = json.load(open(cfg_path))
    work = tempfile.mkdtemp()
    ly = os.path.join(work, 'score.ly')
    open(ly, 'w').write(prepare(open(src).read(), cfg))
    subprocess.run(['convert-ly', '-e', ly], check=True, capture_output=True)
    fixed = open(ly).read().replace('tempoWholesPerMinuteAsMoment', 'tempoWholesPerMinute')
    open(ly, 'w').write(fixed)
    subprocess.run(['lilypond', '-dbackend=svg', '-dno-point-and-click', '-o', 'page', 'score.ly'],
                   cwd=work, check=True, capture_output=True)

    rows = [l.split('\t') for l in open(os.path.join(work, 'notes.tsv')).read().splitlines()]
    pages = sorted(glob.glob(os.path.join(work, 'page*.svg')),
                   key=lambda p: int(re.search(r'(\d*)\.svg$', p).group(1) or 1))
    systems, where = [], {}
    for i, path in enumerate(pages):
        svg, found, size = clean(open(path).read())
        systems.append(dict(w=size[0], h=size[1], svg=svg))
        for n, (x, y) in found.items():
            where[n] = (i, x, y)

    groups = collections.defaultdict(list)
    for r in rows:
        n, main_m, grace, bar, pos, midi, letter, alt, octave, staff, bpm, tied = r
        if int(n) not in where:
            continue
        groups[(float(main_m), float(grace))].append(
            dict(n=int(n), bar=int(bar), pos=float(pos), midi=int(midi), bpm=float(bpm),
                 name=NAMES[int(letter)] + {-2: '𝄫', -1: '♭', 0: '', 1: '♯', 2: '𝄪'}[int(alt)] + octave,
                 h=0 if staff in cfg.get('rightStaves', ['md']) else 1, tied=int(tied)))
    events, tempos, bar_len = [], {}, {}
    for key in sorted(groups):
        g = groups[key]
        sys_i = where[g[0]['n']][0]
        notes = {}
        for h in g:
            _, x, y = where[h['n']]
            old = notes.get(h['midi'])
            if old:                                # two voices share a pitch
                old['ids'].append(h['n'])
                if not h['tied']:
                    old.pop('t', None)
                continue
            notes[h['midi']] = dict(m=h['midi'], n=h['name'], h=h['h'], x=round(x + .66, 2), y=y, ids=[h['n']],
                                    **({'t': 1} if h['tied'] else {}))
        bar = g[0]['bar']
        tempos[bar] = round(g[0]['bpm']) or cfg['tempo']
        events.append(dict(bar=bar, b=round(g[0]['pos'] * 4, 4), sys=sys_i,
                           notes=sorted(notes.values(), key=lambda n: n['m']),
                           **({'g': 1} if key[1] else {})))
        bar_len[bar] = 4
    last = max(bar_len)
    meters = cfg.get('meters', {})
    piece = dict(id=cfg['id'], title=cfg['title'], composer=cfg['composer'], tempo=cfg['tempo'],
                 credit=cfg.get('credit', ''), r=0.8,
                 barLen=[meters.get(str(i), 4) for i in range(1, last + 1)],
                 tempos=[tempos.get(i, cfg['tempo']) for i in range(1, last + 1)],
                 sections=cfg.get('sections', []), systems=systems, events=events)
    json.dump(piece, open(out, 'w'), separators=(',', ':'), ensure_ascii=False)
    print(f'{last} bars, {len(events)} steps, {sum(len(e["notes"]) for e in events)} notes, '
          f'{len(systems)} systems, {os.path.getsize(out) // 1024} KB')


def clean(svg):
    """Shrink one LilyPond page: share glyph outlines, trim it, locate tagged heads."""
    svg = re.sub(r'<style.*?</style>|<!--.*?-->|<\?xml.*?\?>', '', svg, flags=re.S)
    ys, found = [], {}
    stack = [(0.0, 0.0)]
    pending = None
    for m in re.finditer(r'<(/?)(\w+)([^>]*?)(/?)>', svg):
        close, tag, attrs, selfclose = m.groups()
        if close:
            if tag in ('g', 'a'):
                stack.pop()
            continue
        t = re.search(r'translate\(([-\d.]+),\s*([-\d.]+)\)', attrs)
        x, y = stack[-1]
        if t:
            x, y = x + float(t.group(1)), y + float(t.group(2))
        d = re.search(r'data-n="(\d+)"', attrs)
        if d:
            pending = int(d.group(1))
        if tag in ('path', 'rect', 'line', 'polygon'):
            r = re.search(r' y="([-\d.]+)".*? height="([-\d.]+)"', attrs)
            if r:                                   # stems and barlines
                ys += [y + float(r.group(1)), y + float(r.group(1)) + float(r.group(2))]
            else:
                ys.append(y)
            if pending is not None:
                found[pending] = (round(x, 2), round(y, 2))
                pending = None
        if tag in ('g', 'a') and not selfclose:
            stack.append((x, y))
    vb = [float(v) for v in re.search(r'viewBox="([^"]+)"', svg).group(1).split()]
    top, bottom = min(ys) - 4, max(ys) + 4
    body = svg[svg.index('>', svg.index('<svg')) + 1:svg.rindex('</svg>')]
    body = re.sub(r'\s*\n\s*', '', body)
    w, h = round(vb[2], 2), round(bottom - top, 2)
    return (f'<svg viewBox="0 {top:.2f} {w} {h}">{body}</svg>', found, (w, h))


if __name__ == '__main__':
    main(*sys.argv[1:])
