"""Draw the contribution cards in the README from the GitHub contribution calendar.

The default Actions token sees what the public profile shows, so private work
counts only if "Private contributions" is switched on in the profile's
contribution settings. A read-only personal token in the STATS_TOKEN secret
counts it either way.

Usage: python scripts/stats.py OUT_DIR [--calendar calendar.json]
"""
import base64
import datetime as dt
import json
import math
import os
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).parent
FACES = "".join(
    f"@font-face{{font-family:M;font-weight:{w};src:url(data:font/woff2;base64,"
    f"{base64.b64encode((HERE / f'mono-{w}.woff2').read_bytes()).decode()})}}" for w in (500, 700))
CSS = (FACES + "text{font-family:M,ui-monospace,SFMono-Regular,Menlo,Consolas,'Liberation Mono',monospace}"
       ".t{animation:t 3.6s ease-in-out infinite alternate}@keyframes t{from{opacity:.55}to{opacity:1}}"
       "@media (prefers-reduced-motion:reduce){.t{animation:none}}")
THEMES = {
    "dark": dict(bg="#010409", line="#1c2431", off="#161b24", text="#f0f6fc", muted="#8b98a9", link="#58a6ff",
                 ramp=["#12306e", "#1d4fc4", "#3b82f6", "#84c0ff"], edge="none"),
    "light": dict(bg="#f3f6fb", line="#d3dbe7", off="#e2e8f1", text="#0f1b2d", muted="#56657a", link="#1d5bd8",
                  ramp=["#a9ccfb", "#62a1f7", "#2563eb", "#173a9e"], edge="#d3dbe7"),
}
LIMITS = [1, 4, 12, 40]


def graphql(query, token):
    request = urllib.request.Request(
        "https://api.github.com/graphql",
        json.dumps({"query": query}).encode(),
        {"Authorization": f"Bearer {token}", "User-Agent": "readme-stats"},
    )
    with urllib.request.urlopen(request, timeout=30) as response:
        body = json.load(response)
    if body.get("errors"):
        raise SystemExit(f"GitHub API error: {body['errors']}")
    return body["data"]["user"]


def fetch_calendar(login, token):
    user = graphql('{user(login:"%s"){contributionsCollection{contributionCalendar{weeks{'
                   "contributionDays{date contributionCount}}}}}}" % login, token)
    weeks = user["contributionsCollection"]["contributionCalendar"]["weeks"]
    return {d["date"]: d["contributionCount"] for w in weeks for d in w["contributionDays"]}


def text(x, y, s, size, fill, weight=700, anchor="start"):
    return f'<text x="{x:.1f}" y="{y:.1f}" font-size="{size}" font-weight="{weight}" fill="{fill}" text-anchor="{anchor}">{s}</text>'


def box(x, y, w, h, fill, r=2.0, extra=""):
    return f'<rect x="{x:.1f}" y="{y:.1f}" width="{w:.1f}" height="{h:.1f}" rx="{r}" fill="{fill}"{extra}/>'


def card(w, h, title, body, c):
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {w} {h}" width="{w}" height="{h}" role="img">'
            f"<title>{title}</title><style>{CSS}</style>"
            f'<rect x=".75" y=".75" width="{w - 1.5}" height="{h - 1.5}" rx="12" fill="{c["bg"]}" stroke="{c["edge"]}" stroke-width="1.5"/>{body}</svg>\n')


def plural(n, word):
    return f"{n:,} {word}{'' if n == 1 else 's'}"


def runs(days):
    """Longest run of active days with its dates, and the run that is still going."""
    best, start, run = (0, None, None), None, 0
    for day, n in days:
        run = run + 1 if n else 0
        start = day if run == 1 else start
        if run > best[0]:
            best = (run, start, day)
    if not days[-1][1]:  # today may simply not have started yet
        run = 0
        for _, n in reversed(days[:-1]):
            if not n:
                break
            run += 1
    return best, run


def months(days, c):
    """Squares stacked by month; the number above each stack is exact."""
    last, totals = days[-1][0], []
    for back in range(11, -1, -1):
        year, month = divmod(last.year * 12 + last.month - 1 - back, 12)
        totals.append((dt.date(year, month + 1, 1), sum(n for d, n in days if (d.year, d.month) == (year, month + 1))))
    rows, top = 10, max(max(n for _, n in totals), 1)
    unit = next(u for u in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 10 ** 6) if top <= u * rows)
    body = text(20, 36, "By month", 16, c["text"]) + text(400, 36, f"1 block = {unit}", 11.8, c["muted"], 500, "end")
    for i, (month, n) in enumerate(totals):
        x, filled = 20 + i * 32, math.ceil(n / unit)
        for r in range(rows):
            y = 214 - r * 15
            body += box(x, y, 27, 12, c["ramp"][min(3, r * 4 // rows)] if r < filled else c["off"])
        if n:
            body += text(x + 13.5, 214 - filled * 15 + 8, n, 11.5, c["text"], 700, "middle")
        body += text(x + 13.5, 246, f"{month:%b}", 11.2, c["muted"], 500, "middle")
    return card(420, 264, "Contributions by month: " + ", ".join(f"{m:%B} {n}" for m, n in totals), body, c)


def streak(days, c):
    (longest, first, final), now = runs(days)
    total = sum(n for _, n in days)
    ring = 2 * math.pi * 42
    part = ring * min(1, now / longest) if longest else 0
    body = (f'<path d="M138 38V140M282 38V140" stroke="{c["line"]}" stroke-width="1.5"/>'
            + text(70, 92, f"{total:,}", 27, c["text"], 700, "middle") + text(70, 120, "contributions", 12, c["text"], 500, "middle")
            + text(70, 140, "last 12 months", 10.8, c["muted"], 500, "middle")
            + f'<circle cx="210" cy="78" r="42" fill="none" stroke="{c["off"]}" stroke-width="7"/>'
            + f'<circle cx="210" cy="78" r="42" fill="none" stroke="{c["ramp"][2]}" stroke-width="7" stroke-dasharray="{part:.1f} {ring:.1f}" transform="rotate(-90 210 78)"/>'
            + text(210, 87, now, 26, c["text"], 700, "middle") + text(210, 146, "current run, days", 12, c["link"], 700, "middle")
            + text(350, 92, longest, 27, c["text"], 700, "middle") + text(350, 120, "longest run", 12, c["text"], 500, "middle")
            + (text(350, 140, f"{first:%b} {first.day} to {final:%b} {final.day}", 10.8, c["muted"], 500, "middle") if longest else ""))
    return card(420, 176, f"{total:,} contributions, current run {plural(now, 'day')}, longest run {plural(longest, 'day')}", body, c)


def weekdays(days, c):
    names = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"]
    totals = [sum(n for d, n in days if d.weekday() == i) for i in range(7)]
    top, cells = max(max(totals), 1), 24
    body = text(20, 34, "By weekday", 16, c["text"])
    for i, n in enumerate(totals):
        y, filled = 48 + i * 17, math.ceil(n / top * cells)
        body += text(20, y + 10, names[i], 11.8, c["muted"], 500) + text(400, y + 10, n, 12, c["text"], 700, "end")
        body += "".join(box(56 + k * 12.4, y, 10, 11, c["ramp"][min(3, k * 4 // cells)] if k < filled else c["off"]) for k in range(cells))
    return card(420, 176, "Contributions by weekday: " + ", ".join(f"{a} {b}" for a, b in zip(names, totals)), body, c)


def trend(days, c, mobile):
    weeks = [(days[i][0], sum(n for _, n in days[i:i + 7])) for i in range(len(days) % 7, len(days), 7)]
    w, h = (360, 250) if mobile else (846, 230)
    left, right, top, foot = 44, w - 22, 66, h - 38
    peak = max(max(n for _, n in weeks), 4)
    step = next(s for s in (1, 2, 5, 10, 20, 25, 50, 100, 200, 500, 1000, 5000) if peak <= s * 4)
    roof = step * math.ceil(peak / step)

    def px(i):
        return left + (right - left) * i / (len(weeks) - 1)

    def py(n):
        return foot - (foot - top) * n / roof

    body = text(20, 36, "Contributions per week", 16, c["text"])
    for n in range(0, roof + 1, step):
        body += f'<path d="M{left} {py(n):.1f}H{right}" stroke="{c["line"]}" stroke-width="1.2"/>' + text(left - 9, py(n) + 4, n, 11.2, c["muted"], 500, "end")
    seen = days[0][0].month
    for i, (day, _) in enumerate(weeks):
        if day.month != seen:
            seen = day.month
            if (not mobile or seen % 3 == 1) and px(i) < right - 12:
                body += text(px(i), foot + 22, f"{day:%b}", 11.2, c["muted"], 500, "middle")
    line = "L".join(f"{px(i):.1f} {py(n):.1f}" for i, (_, n) in enumerate(weeks))
    body += (f'<path d="M{left} {foot}L{line}L{right} {foot}z" fill="{c["ramp"][1]}" fill-opacity=".28"/>'
             f'<path d="M{line}" fill="none" stroke="{c["link"]}" stroke-width="2.4" stroke-linejoin="round"/>')
    i = max(range(len(weeks)), key=lambda k: weeks[k][1])
    x, y = px(i), py(weeks[i][1])
    body += box(x - 4, y - 4, 8, 8, c["ramp"][3], 2, ' class="t"') + text(x - 10 if x > 90 else x + 10, y + 4, weeks[i][1], 13, c["text"], 700, "end" if x > 90 else "start")
    return card(w, h, f"Contributions per week over the last year, at most {weeks[i][1]}", body, c)


def calendar(days, c, mobile):
    """One square a day, a column a week starting on Sunday."""
    if mobile:
        days = days[-182:]
    active = [n for _, n in days if n]
    busiest = max(days, key=lambda d: d[1])
    facts = [(f"{sum(active):,}", "contributions"), (len(active), "active days"), (busiest[1], f"on {busiest[0]:%b} {busiest[0].day}")]
    count = 26 if mobile else 53
    end, counts = days[-1][0], dict(days)
    first = end - dt.timedelta(days=(end.weekday() + 1) % 7 + 7 * (count - 1))
    w, h, x0, y0, pitch, size = (360, 246, 20, 74, 12.4, 10.2) if mobile else (846, 218, 58, 72, 11.9, 9.8)
    body = text(20, 36, "Contributions", 16, c["text"]) + text(154, 36, "last 6 months" if mobile else "last 12 months", 11.8, c["muted"], 500)
    month, free = None, -1
    for i in range(count * 7):
        day = first + dt.timedelta(days=i)
        col, row = divmod(i, 7)
        if day > end:
            break
        level = sum(counts.get(day, 0) >= limit for limit in LIMITS)
        body += box(x0 + col * pitch, y0 + row * pitch, size, size, c["ramp"][level - 1] if level else c["off"], 2,
                    f' class="t" style="animation-delay:{-(col * 7 % 11) * .5}s"' if level > 2 else "")
        if row == 0 and day.month != month:
            month = day.month
            if col >= free and col < count - 2:
                body += text(x0 + col * pitch, y0 - 10, f"{day:%b}", 11, c["muted"], 500)
                free = col + 3
    if mobile:
        for i, (n, label) in enumerate(facts):
            body += text(20 + 118 * i, 202, n, 22, c["text"]) + text(20 + 118 * i, 222, label, 11.5, c["muted"], 500)
    else:
        for row, name in ((1, "Mon"), (3, "Wed"), (5, "Fri")):
            body += text(22, y0 + row * pitch + 9, name, 11, c["muted"], 500)
        x, y = 554, y0 + 7 * pitch + 13
        body += (text(x - 8, y + 10, "Less", 11, c["muted"], 500) + text(x + 104, y + 10, "More", 11, c["muted"], 500)
                 + "".join(box(x + 28 + i * 14, y, 11, 11, f) for i, f in enumerate([c["off"], *c["ramp"]])))
        body += f'<path d="M706 34V186" stroke="{c["line"]}" stroke-width="1.5"/>'
        for i, (n, label) in enumerate(facts):
            body += text(724, 56 + 54 * i, n, 22, c["text"]) + text(724, 74 + 54 * i, label, 11.8, c["muted"], 500)
    return card(w, h, f"{facts[0][0]} contributions on {facts[1][0]} active days in the last {'6' if mobile else '12'} months, at most {facts[2][0]} {facts[2][1]}", body, c)


def main():
    out = Path(sys.argv[1])
    if "--calendar" in sys.argv:
        raw = json.loads(Path(sys.argv[sys.argv.index("--calendar") + 1]).read_text())
    else:
        token = os.environ.get("STATS_TOKEN") or os.environ["GITHUB_TOKEN"]
        raw = fetch_calendar(os.environ["GITHUB_REPOSITORY_OWNER"], token)
    days = sorted((dt.date.fromisoformat(d), n) for d, n in raw.items())
    out.mkdir(parents=True, exist_ok=True)
    for theme, c in THEMES.items():
        cards = {"months": months(days, c), "streak": streak(days, c), "weekdays": weekdays(days, c)}
        for suffix, mobile in (("", False), ("-mobile", True)):
            cards["trend" + suffix] = trend(days, c, mobile)
            cards["calendar" + suffix] = calendar(days, c, mobile)
        for name, svg in cards.items():
            (out / f"{name}-{theme}.svg").write_text(svg)


if __name__ == "__main__":
    main()
