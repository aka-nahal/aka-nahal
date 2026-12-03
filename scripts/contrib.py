#!/usr/bin/env python3
"""Render assets/contrib.svg: streak, totals and a year heatmap in the tty style.

Live:    GITHUB_TOKEN=... python3 scripts/contrib.py --login aka-nahal
Offline: python3 scripts/contrib.py --data days.json   ({"days": {"YYYY-MM-DD": n}, "total": n, "since": "2018"})
"""
import argparse, datetime as dt, json, os, random, sys, urllib.request

API = "https://api.github.com/graphql"
GREEN, DIM, BG, EDGE = "#3fb950", "#4f7a4f", "#070b07", "#1f3d1f"
W, H = 860, 240


def gql(query, token, **variables):
    req = urllib.request.Request(
        API,
        data=json.dumps({"query": query, "variables": variables}).encode(),
        headers={"Authorization": f"bearer {token}", "User-Agent": "contrib-card"},
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        out = json.load(r)
    if out.get("errors"):
        sys.exit(f"graphql error: {out['errors']}")
    return out["data"]


def fetch(login, token):
    years = gql(
        "query($l:String!){user(login:$l){contributionsCollection{contributionYears}}}",
        token, l=login,
    )["user"]["contributionsCollection"]["contributionYears"]
    cal = "contributionCalendar{totalContributions weeks{contributionDays{date contributionCount}}}"
    parts = [f"y{y}:contributionsCollection(from:\"{y}-01-01T00:00:00Z\",to:\"{y}-12-31T23:59:59Z\"){{{cal}}}" for y in years]
    parts.append(f"last:contributionsCollection{{{cal}}}")
    user = gql(f"query($l:String!){{user(login:$l){{{' '.join(parts)}}}}}", token, l=login)["user"]
    days, total = {}, 0
    for key, coll in user.items():
        c = coll["contributionCalendar"]
        if key != "last":
            total += c["totalContributions"]
        for w in c["weeks"]:
            for d in w["contributionDays"]:
                days[d["date"]] = d["contributionCount"]
    return {"days": days, "total": total, "since": str(min(years)) if years else ""}


def streaks(days, today):
    """Current streak (today may still be empty) and the longest run."""
    cur, d = 0, today
    if days.get(d.isoformat(), 0) == 0:
        d -= dt.timedelta(days=1)
    end = d
    while days.get(d.isoformat(), 0) > 0:
        cur += 1
        d -= dt.timedelta(days=1)
    cur_range = (d + dt.timedelta(days=1), end) if cur else None
    best, run, best_range, start = 0, 0, None, None
    for k in sorted(days):
        day = dt.date.fromisoformat(k)
        if days[k] > 0:
            if run and prev == day - dt.timedelta(days=1):
                run += 1
            else:
                run, start = 1, day
            if run > best:
                best, best_range = run, (start, day)
        else:
            run = 0
        prev = day
    return cur, cur_range, best, best_range


def fmt(d):
    return d.strftime("%b %d").lower()


def render(data, today):
    days = {k: v for k, v in data["days"].items() if k <= today.isoformat()}
    cur, cur_r, best, best_r = streaks(days, today)
    # heatmap: 53 weeks ending this week, Sunday first like GitHub
    first = today - dt.timedelta(days=(today.weekday() + 1) % 7 + 52 * 7)
    grid = [first + dt.timedelta(days=i) for i in range((today - first).days + 1)]
    year = sum(days.get(d.isoformat(), 0) for d in grid)
    nz = sorted(v for v in (days.get(d.isoformat(), 0) for d in grid) if v)
    q = [nz[int(len(nz) * f)] for f in (.25, .5, .75)] if nz else [1, 2, 3]
    peak_d = max(grid, key=lambda d: days.get(d.isoformat(), 0))
    peak = days.get(peak_d.isoformat(), 0)
    hot = set()
    if cur_r:
        d = cur_r[0]
        while d <= cur_r[1]:
            hot.add(d)
            d += dt.timedelta(days=1)

    def level(n):
        return 0 if n == 0 else 1 + sum(n > t for t in q)

    op = [.08, .28, .5, .74, 1]
    X0, Y0, S, C = 250, 76, 11, 9
    out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" role="img" '
           f'aria-label="{data["total"]:,} contributions since {data["since"]}, current streak {cur} days, longest {best} days">',
           "<style>",
           ".rain line{animation:fall linear infinite}",
           f"@keyframes fall{{from{{transform:translateY(-30px)}}to{{transform:translateY({H + 10}px)}}}}",
           f".t{{font-family:ui-monospace,SFMono-Regular,Menlo,Consolas,'DejaVu Sans Mono',monospace;fill:{GREEN}}}",
           f".dim{{fill:{DIM}}}.s{{font-size:11px}}.m{{font-size:13px}}",
           ".col{animation:on .5s ease-out both}",
           "@keyframes on{from{opacity:0}to{opacity:1}}",
           ".hot{animation:hot 2.4s ease-in-out infinite}",
           "@keyframes hot{50%{opacity:.5}}",
           ".cur{animation:blink 1s steps(1) infinite}",
           "@keyframes blink{50%{opacity:0}}",
           "</style><defs>",
           '<pattern id="scan" width="4" height="3" patternUnits="userSpaceOnUse"><rect width="4" height="1" fill="#000" fill-opacity=".35"/></pattern>',
           '<filter id="glow" x="-20%" y="-40%" width="140%" height="180%"><feGaussianBlur stdDeviation="3" result="b"/><feMerge><feMergeNode in="b"/><feMergeNode in="SourceGraphic"/></feMerge></filter>',
           '<radialGradient id="vig" cx="50%" cy="50%" r="75%"><stop offset="60%" stop-color="#000" stop-opacity="0"/><stop offset="100%" stop-color="#000" stop-opacity=".6"/></radialGradient>',
           f'<clipPath id="scr"><rect width="{W}" height="{H}" rx="10"/></clipPath></defs>',
           f'<g clip-path="url(#scr)"><rect width="{W}" height="{H}" fill="{BG}"/>']
    rnd = random.Random(7)
    out.append('<g class="rain">')
    for _ in range(26):
        x, ln = rnd.randint(4, W - 4), rnd.randint(10, 22)
        out.append(f'<line x1="{x}" y1="0" x2="{x - 2}" y2="{ln}" stroke="{GREEN}" stroke-opacity="{rnd.uniform(.12, .32):.2f}" '
                   f'style="animation-duration:{rnd.uniform(.9, 1.8):.2f}s;animation-delay:-{rnd.uniform(0, 1.8):.2f}s"/>')
    out.append("</g>")
    # title bar
    out += [f'<rect width="{W}" height="24" fill="#0b130b"/><line x1="0" y1="24.5" x2="{W}" y2="24.5" stroke="{EDGE}"/>',
            f'<text class="t dim s" x="{W / 2}" y="16" text-anchor="middle">tty2 — lone@detective: ~/contrib</text>',
            f'<text class="t dim s" x="{W - 16}" y="16" text-anchor="end">synced {fmt(today)}</text>',
            f'<text class="t dim m" x="32" y="52"><tspan fill="{GREEN}">$</tspan> git log --author=lone | streak</text>']
    # left panel
    out += [f'<text class="t dim s" x="32" y="86">current streak</text>',
            f'<text class="t" x="30" y="138" font-size="54" font-weight="700" filter="url(#glow)">{cur}</text>',
            f'<text class="t m" x="{36 + 33 * len(str(cur))}" y="138">day{"" if cur == 1 else "s"}</text>',
            f'<text class="t dim s" x="32" y="158">{fmt(cur_r[0]) + " → " + fmt(cur_r[1]) if cur_r else "start one today"}</text>',
            f'<line x1="32" y1="174.5" x2="214" y2="174.5" stroke="{EDGE}"/>',
            f'<text class="t dim s" x="32" y="194">longest</text><text class="t dim s" x="146" y="194">total</text>',
            f'<text class="t" x="32" y="216" font-size="20" font-weight="700">{best}d</text>',
            f'<text class="t" x="146" y="216" font-size="20" font-weight="700">{data["total"]:,}</text>',
            f'<text class="t dim" x="32" y="230" font-size="10">{fmt(best_r[0]) + " → " + fmt(best_r[1]) if best_r else ""}</text>',
            f'<text class="t dim" x="146" y="230" font-size="10">since {data["since"]}</text>']
    # heatmap
    for wi in range(53):
        col = [d for d in grid[wi * 7:wi * 7 + 7]]
        if not col:
            break
        x = X0 + wi * S
        firsts = [d for d in col if d.day == 1]
        if firsts and wi < 51:
            out.append(f'<text class="t dim" x="{x}" y="{Y0 - 6}" font-size="10">{firsts[0].strftime("%b").lower()}</text>')
        out.append(f'<g class="col" style="animation-delay:{wi * .03:.2f}s">')
        for d in col:
            n = days.get(d.isoformat(), 0)
            y = Y0 + ((d.weekday() + 1) % 7) * S
            cls = ' class="hot"' if d in hot else ""
            out.append(f'<rect{cls} x="{x}" y="{y}" width="{C}" height="{C}" rx="1.5" fill="{GREEN}" fill-opacity="{op[level(n)]}"><title>{n} on {d.isoformat()}</title></rect>')
        out.append("</g>")
    ty = Y0 + ((today.weekday() + 1) % 7) * S
    tx = X0 + ((today - first).days // 7) * S
    out.append(f'<rect class="cur" x="{tx - 1.5}" y="{ty - 1.5}" width="{C + 3}" height="{C + 3}" rx="2" fill="none" stroke="{GREEN}"/>')
    # legend + footer
    ly = Y0 + 7 * S + 18
    out.append(f'<text class="t dim" x="{X0}" y="{ly + 8}" font-size="10">less</text>')
    for i, o in enumerate(op):
        out.append(f'<rect x="{X0 + 30 + i * S}" y="{ly}" width="{C}" height="{C}" rx="1.5" fill="{GREEN}" fill-opacity="{o}"/>')
    out.append(f'<text class="t dim" x="{X0 + 34 + 5 * S}" y="{ly + 8}" font-size="10">more</text>')
    out.append(f'<text class="t dim s" x="{X0 + 53 * S - 2}" y="{ly + 8}" text-anchor="end">{year:,} in the last year · peak {peak} on {fmt(peak_d)}</text>')
    out.append(f'<text class="t dim m" x="{X0}" y="{ly + 44}">it rained {year:,} times this year.<tspan fill="{GREEN}" class="cur">_</tspan></text>')
    out += [f'<rect width="{W}" height="{H}" fill="url(#scan)"/><rect width="{W}" height="{H}" fill="url(#vig)"/></g>',
            f'<rect x=".5" y=".5" width="{W - 1}" height="{H - 1}" rx="10" fill="none" stroke="{EDGE}"/></svg>']
    return "\n".join(out) + "\n"


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--login", default=os.environ.get("GITHUB_REPOSITORY_OWNER", "aka-nahal"))
    p.add_argument("--data", help="offline JSON instead of the API")
    p.add_argument("--today", help="YYYY-MM-DD, defaults to today in UTC")
    p.add_argument("--out", default="assets/contrib.svg")
    a = p.parse_args()
    if a.data:
        data = json.load(open(a.data))
    else:
        token = os.environ.get("GITHUB_TOKEN") or sys.exit("GITHUB_TOKEN is not set")
        data = fetch(a.login, token)
    today = dt.date.fromisoformat(a.today) if a.today else dt.datetime.now(dt.timezone.utc).date()
    if not data["days"]:
        sys.exit("no contribution data, keeping the old card")
    svg = render(data, today)
    with open(a.out, "w") as f:
        f.write(svg)
    print(f"wrote {a.out}: total {data['total']}")


if __name__ == "__main__":
    main()
