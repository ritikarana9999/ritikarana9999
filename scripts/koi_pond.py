#!/usr/bin/env python3
"""Turn a GitHub contribution graph into an animated pixel koi pond.

Each day with contributions becomes a lily pad (bigger = more commits).
Two koi find their way around the pads, leaving ripples behind them, and
the pads wobble when a fish brushes past.

Usage (in GitHub Actions):   GITHUB_TOKEN=... GITHUB_USER=you python koi_pond.py dist/koi-pond.svg
Usage (offline demo):        python koi_pond.py out.svg --demo demo.json
Standard library only.
"""
import json, math, os, random, sys, urllib.request, heapq, datetime

CS = 14                      # cell size in px
OX, OY = 22, 40              # grid offset
COLS, ROWS = 53, 7
W, H = OX*2 + COLS*CS, OY + ROWS*CS + 22
SPEED = 55                   # fish speed, px per second

LEVELS = {"NONE": 0, "FIRST_QUARTILE": 1, "SECOND_QUARTILE": 2, "THIRD_QUARTILE": 3, "FOURTH_QUARTILE": 4}

# ---------- data ----------
def fetch(user, token):
    q = """query($login:String!){user(login:$login){contributionsCollection{contributionCalendar{
      totalContributions weeks{contributionDays{date weekday contributionLevel}}}}}}"""
    req = urllib.request.Request("https://api.github.com/graphql",
        data=json.dumps({"query": q, "variables": {"login": user}}).encode(),
        headers={"Authorization": f"bearer {token}", "Content-Type": "application/json"})
    cal = json.load(urllib.request.urlopen(req))["data"]["user"]["contributionsCollection"]["contributionCalendar"]
    return cal

def to_grid(cal):
    weeks = cal["weeks"][-COLS:]
    grid = [[-1]*ROWS for _ in range(COLS)]          # -1 = day doesn't exist yet
    first_days = []
    for c, wk in enumerate(weeks):
        for d in wk["contributionDays"]:
            grid[c][d["weekday"]] = LEVELS[d["contributionLevel"]]
        first_days.append(wk["contributionDays"][0]["date"])
    return grid, first_days, cal["totalContributions"]

# ---------- pixel helpers ----------
FONT = {
 'A':[".X.","X.X","XXX","X.X","X.X"],'B':["XX.","X.X","XX.","X.X","XX."],'C':[".XX","X..","X..","X..",".XX"],
 'D':["XX.","X.X","X.X","X.X","XX."],'E':["XXX","X..","XX.","X..","XXX"],'F':["XXX","X..","XX.","X..","X.."],
 'G':[".XX","X..","X.X","X.X",".XX"],'I':["XXX",".X.",".X.",".X.","XXX"],'J':["..X","..X","..X","X.X",".X."],
 'K':["X.X","X.X","XX.","X.X","X.X"],'L':["X..","X..","X..","X..","XXX"],'M':["X...X","XX.XX","X.X.X","X...X","X...X"],
 'N':["X..X","XX.X","X.XX","X..X","X..X"],'O':[".X.","X.X","X.X","X.X",".X."],'P':["XX.","X.X","XX.","X..","X.."],
 'R':["XX.","X.X","XX.","X.X","X.X"],'S':[".XX","X..",".X.","..X","XX."],'T':["XXX",".X.",".X.",".X.",".X."],
 'U':["X.X","X.X","X.X","X.X","XXX"],'V':["X.X","X.X","X.X","X.X",".X."],'Y':["X.X","X.X",".X.",".X.",".X."],
 ' ':["..","..","..","..",".."],
 '0':["XXX","X.X","X.X","X.X","XXX"],'1':[".X.","XX.",".X.",".X.","XXX"],'2':["XX.","..X",".X.","X..","XXX"],
 '3':["XX.","..X",".X.","..X","XX."],'4':["X.X","X.X","XXX","..X","..X"],'5':["XXX","X..","XX.","..X","XX."],
 '6':[".XX","X..","XXX","X.X","XXX"],'7':["XXX","..X",".X.",".X.",".X."],'8':["XXX","X.X","XXX","X.X","XXX"],
 '9':["XXX","X.X","XXX","..X","XX."],
}
def sprite(rows, pal, px, ox=0, oy=0):
    out = []
    for j, row in enumerate(rows):
        x = 0
        while x < len(row):
            ch = row[x]
            if ch not in pal: x += 1; continue
            x0 = x
            while x < len(row) and row[x] == ch: x += 1
            out.append(f'<rect x="{ox+x0*px:g}" y="{oy+j*px:g}" width="{(x-x0)*px}" height="{px}" fill="{pal[ch]}"/>')
    return "".join(out)

def text(s, x, y, px, col):
    out, cx = [], x
    for ch in s.upper():
        g = FONT.get(ch, FONT[' '])
        out.append(sprite(g, {'X': col}, px, cx, y)); cx += (len(g[0])+1)*px
    return "".join(out)

def disc_rows(r):
    n = 2*r+1
    return ["".join("X" if (x-r)**2+(y-r)**2 <= r*r+r*0.6 else "." for x in range(n)) for y in range(n)]

# top-down koi, facing right
KOI = [
 "..........ff....",
 "T....OOOOOOO....",
 "TT.OOOWWOOOOOk..",
 "TTTOOWWWOOOOOOO.",
 "TT.OOOOOWWOOOk..",
 "T....OOOOOOO....",
 "..........ff....",
]
KOI_B = [r[:3].replace("T", ".") + r[3:] for r in KOI]
TAIL_B = ["", ".T", "TT", "TTT", "TT", "T", ""]
GOLD = {'O':'#F2B33D','W':'#FFF4DC','k':'#2B1B12','f':'#F7C96A','T':'#F7C96A'}
WHITE = {'O':'#F7F3EA','W':'#E8613C','k':'#2B1B12','f':'#FBE7DD','T':'#F6D6C8'}

# ---------- pathfinding ----------
def center(c, r): return (OX + c*CS + CS/2, OY + r*CS + CS/2)

def astar(free, a, b):
    def h(p): return math.hypot(p[0]-b[0], p[1]-b[1])
    openq, came, g = [(h(a), a)], {a: None}, {a: 0}
    while openq:
        _, cur = heapq.heappop(openq)
        if cur == b: break
        for dc in (-1, 0, 1):
            for dr in (-1, 0, 1):
                if not dc and not dr: continue
                n = (cur[0]+dc, cur[1]+dr)
                if n not in free: continue
                if dc and dr and ((cur[0]+dc, cur[1]) not in free or (cur[0], cur[1]+dr) not in free): continue
                ng = g[cur] + (1.414 if dc and dr else 1)
                if ng < g.get(n, 1e9):
                    g[n], came[n] = ng, cur
                    heapq.heappush(openq, (ng + h(n), n))
    if b not in came: return None
    path, p = [], b
    while p: path.append(p); p = came[p]
    return path[::-1]

def swim_path(grid, rng, reverse=False):
    free = {(c, r) for c in range(COLS) for r in range(ROWS) if grid[c][r] == 0 or grid[c][r] == -1}
    obstacles = {(c, r) for c in range(COLS) for r in range(ROWS) if grid[c][r] > 0}
    def near_obstacle(p): return any((p[0]+dc, p[1]+dr) in obstacles for dc in (-1,0,1) for dr in (-1,0,1))
    bands = list(range(0, COLS, 5))
    if reverse: bands = bands[::-1]
    way = []
    for b in bands:
        cand = [p for p in free if b <= p[0] < b+5]
        if not cand: continue
        close = [p for p in cand if near_obstacle(p)]
        way.append(rng.choice(close if close and rng.random() < .75 else cand))
    cells = [way[0]]
    for a, b in zip(way, way[1:]):
        seg = astar(free, a, b)
        if seg: cells += seg[1:]
    pts = [center(*p) for p in cells]
    off = -40 if not reverse else W+40
    pts = [(off, pts[0][1])] + pts + [((W+40) if not reverse else -40, pts[-1][1])]
    return pts

def smooth(pts):
    """Catmull-Rom through points -> SVG path + dense samples (x, y, cumulative length)."""
    d = [f"M{pts[0][0]:.1f},{pts[0][1]:.1f}"]
    samples, L, prev = [], 0.0, pts[0]
    for i in range(len(pts)-1):
        p0 = pts[max(i-1, 0)]; p1 = pts[i]; p2 = pts[i+1]; p3 = pts[min(i+2, len(pts)-1)]
        c1 = (p1[0]+(p2[0]-p0[0])/6, p1[1]+(p2[1]-p0[1])/6)
        c2 = (p2[0]-(p3[0]-p1[0])/6, p2[1]-(p3[1]-p1[1])/6)
        d.append(f"C{c1[0]:.1f},{c1[1]:.1f} {c2[0]:.1f},{c2[1]:.1f} {p2[0]:.1f},{p2[1]:.1f}")
        for k in range(1, 9):
            t = k/8; u = 1-t
            x = u**3*p1[0]+3*u*u*t*c1[0]+3*u*t*t*c2[0]+t**3*p2[0]
            y = u**3*p1[1]+3*u*u*t*c1[1]+3*u*t*t*c2[1]+t**3*p2[1]
            L += math.hypot(x-prev[0], y-prev[1]); prev = (x, y); samples.append((x, y, L))
    return " ".join(d), samples, L

def kt(*vals):  # keyTimes string, strictly increasing within [0,1]
    out, last = [], -1
    for v in vals:
        v = min(max(v, last+0.0005 if last >= 0 else 0), 1); out.append(v); last = v
    out[0], out[-1] = 0, 1
    return ";".join(f"{v:.4f}" for v in out)

# ---------- render ----------
def render(grid, first_days, total, seed=None):
    rng = random.Random(seed if seed is not None else datetime.date.today().isoformat())
    body = [f'<rect width="{W}" height="{H}" fill="#0D2B36"/>']
    shades = ["#113A47", "#123E4B", "#10364300"[:7]]
    for c in range(COLS):
        for r in range(ROWS):
            if grid[c][r] == -1: continue
            x, y = OX + c*CS, OY + r*CS
            body.append(f'<rect x="{x+1}" y="{y+1}" width="{CS-2}" height="{CS-2}" fill="{rng.choice(shades)}"/>')
    # month labels
    last = None
    for c, d in enumerate(first_days):
        m = datetime.date.fromisoformat(d).strftime("%b")
        if m != last and c < COLS-2:
            body.append(text(m, OX + c*CS, OY-11, 1.5, "#7FC8D3")); last = m
    body.append(text(f"{total} contributions", OX, 10, 2, "#E0F7FA"))
    body.append(text("a koi pond", W-OX-58, 10, 2, "#26C6DA"))
    # twinkles on the water
    for _ in range(18):
        x = OX + rng.randrange(COLS*CS); y = OY + rng.randrange(ROWS*CS)
        body.append(f'<rect class="tw" x="{x}" y="{y}" width="2" height="2" fill="#B2EBF2" style="animation-delay:-{rng.uniform(0,4):.2f}s"/>')

    fishes = []
    for i, (pal, scale, rev) in enumerate([(GOLD, 1.0, False), (WHITE, 0.8, True)]):
        pts = swim_path(grid, rng, reverse=rev)
        d, samples, L = smooth(pts)
        fishes.append((pal, scale, d, samples, L / SPEED, rev))

    # lily pads (obstacles) with wobble when a fish passes
    pad_col = {1: ("#2F6B4A", "#24563B"), 2: ("#3F8A55", "#2F6B4A"), 3: ("#5DBB63", "#3F9A4C"), 4: ("#7FD07A", "#4FAE55")}
    ripples = []
    for c in range(COLS):
        for r in range(ROWS):
            lv = grid[c][r]
            if lv <= 0: continue
            cx, cy = center(c, r); rad = {1: 2, 2: 2, 3: 3, 4: 3}[lv]; px = 2 if lv in (1, 3) else 2
            rows = disc_rows(rad)
            rows = [row[:rad] + ("." if j < rad else row[rad]) + row[rad+1:] for j, row in enumerate(rows)]  # notch
            pad = sprite(rows, {'X': pad_col[lv][0]}, px, cx - (rad+.5)*px, cy - (rad+.5)*px)
            pad += f'<rect x="{cx-rad*px:g}" y="{cy+(rad-1)*px:g}" width="{2*rad*px}" height="{px}" fill="{pad_col[lv][1]}"/>'
            if lv == 4:
                pad += sprite([".p.", "pyp", ".p."], {'p': '#F7B6CF', 'y': '#FFF6C9'}, 1.5, cx+1, cy-5)
            anims = []
            for (_, _, _, samples, dur, _) in fishes:
                best = min(samples, key=lambda s: (s[0]-cx)**2+(s[1]-cy)**2)
                if math.hypot(best[0]-cx, best[1]-cy) < CS*1.3:
                    t = best[2] / samples[-1][2]
                    anims.append(f'<animateTransform attributeName="transform" type="translate" dur="{dur:.2f}s" repeatCount="indefinite" '
                                 f'values="0 0;0 0;1 -1.5;-1 1;0 0;0 0" keyTimes="{kt(0,t,t+.008,t+.016,t+.025,1)}" additive="sum"/>')
                    ripples.append((cx, cy, t, dur, 11))
            body.append(f'<g>{pad}{"".join(anims)}</g>')

    # wake ripples behind each fish
    for (_, _, _, samples, dur, _) in fishes:
        step, nxt = 38, 20
        for (x, y, l) in samples:
            if l >= nxt and OX < x < W-OX:
                ripples.append((x, y, l/samples[-1][2], dur, 7)); nxt += step
    for (x, y, t, dur, rmax) in ripples:
        k = kt(0, t, t+.04, 1); ko = kt(0, t, t+.004, t+.04, 1)
        body.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="0" fill="none" stroke="#7FC8D3" stroke-width="1" opacity="0" shape-rendering="auto">'
                    f'<animate attributeName="r" dur="{dur:.2f}s" repeatCount="indefinite" values="1;1;{rmax};{rmax}" keyTimes="{k}"/>'
                    f'<animate attributeName="opacity" dur="{dur:.2f}s" repeatCount="indefinite" values="0;0;.8;0;0" keyTimes="{ko}"/></circle>')

    # fish on top
    for (pal, scale, d, samples, dur, rev) in fishes:
        px = 2*scale
        fish = (sprite(KOI_B, pal, px, -8*px, -3.5*px) +
                f'<g class="fa">{sprite(KOI[:0] + [r[:3] for r in KOI], pal, px, -8*px, -3.5*px)}</g>'
                f'<g class="fb">{sprite(TAIL_B, pal, px, -8*px, -3.5*px)}</g>')
        shadow = f'<ellipse cx="2" cy="3" rx="{9*scale:.1f}" ry="{4*scale:.1f}" fill="#06181F" opacity=".35" shape-rendering="auto"/>'
        body.append(f'<g>{shadow}{fish}<animateMotion dur="{dur:.2f}s" repeatCount="indefinite" rotate="auto" path="{d}"/></g>')

    css = (".tw{animation:tw 4s ease-in-out infinite;opacity:0}@keyframes tw{50%{opacity:.9}}"
           ".fa{animation:fa .45s steps(1) infinite}.fb{animation:fb .45s steps(1) infinite}"
           "@keyframes fa{0%{opacity:1}50%{opacity:0}}@keyframes fb{0%{opacity:0}50%{opacity:1}}")
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" shape-rendering="crispEdges" '
            f'role="img" aria-label="{total} contributions drawn as lily pads, with koi swimming between them">'
            f'<title>{total} contributions in the last year, as a koi pond</title><style>{css}</style>{"".join(body)}</svg>')

if __name__ == "__main__":
    out = sys.argv[1] if len(sys.argv) > 1 else "koi-pond.svg"
    if "--demo" in sys.argv:
        cal = json.load(open(sys.argv[sys.argv.index("--demo")+1]))
    else:
        cal = fetch(os.environ["GITHUB_USER"], os.environ["GITHUB_TOKEN"])
    grid, first_days, total = to_grid(cal)
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    open(out, "w").write(render(grid, first_days, total))
    print("wrote", out)
