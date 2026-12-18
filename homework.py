"""Homework tracker: reads your Brightspace calendar feed and builds homework.html.

Run:  python homework.py            (uses settings.json, or Downloads\\feed.ics)
      python homework.py <file-or-link>
"""
import html
import json
import os
import re
import sys
import urllib.request
import webbrowser
from datetime import datetime, timedelta, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
SETTINGS = HERE / "settings.json"
OUT = HERE / "homework.html"  # change with --out=<path>
DEFAULT_FILE = Path.home() / "Downloads" / "feed.ics"
SUMMARY_CHARS = 220


# ---------- getting the feed ----------

def feed_source():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    if args:
        return args[0]
    if os.environ.get("HOMEWORK_FEED"):  # used by the GitHub Actions build
        return os.environ["HOMEWORK_FEED"]
    if SETTINGS.exists():
        src = json.loads(SETTINGS.read_text(encoding="utf-8")).get("feed")
        if src:
            return src
    return str(DEFAULT_FILE)


def read_feed(src):
    if re.match(r"(?i)^(https?|webcal)://", src):
        url = re.sub(r"(?i)^webcal://", "https://", src)
        with urllib.request.urlopen(url, timeout=30) as r:
            return r.read().decode("utf-8", "replace")
    return Path(src).expanduser().read_text(encoding="utf-8", errors="replace")


# ---------- parsing the .ics ----------

def unescape(v):
    return re.sub(r"\\([\\,;nN])", lambda m: "\n" if m.group(1) in "nN" else m.group(1), v)


def parse_events(text):
    text = re.sub(r"\r?\n[ \t]", "", text)  # unfold continued lines
    events, cur = [], None
    for line in text.splitlines():
        if line == "BEGIN:VEVENT":
            cur = {}
        elif line == "END:VEVENT":
            if cur is not None:
                events.append(cur)
            cur = None
        elif cur is not None and ":" in line:
            key, val = line.split(":", 1)
            cur[key.split(";")[0]] = unescape(val)
    return events


def parse_time(v):
    if not v:
        return None
    if len(v) == 8:  # all-day date
        return datetime.strptime(v, "%Y%m%d").astimezone()
    dt = datetime.strptime(v.rstrip("Z"), "%Y%m%dT%H%M%S")
    if v.endswith("Z"):
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone()  # to this computer's local time


# ---------- turning events into assignments ----------

def short_course(loc):
    # "MA121-01-03-04 Calculus I" -> code "MA121", name "Calculus I"
    m = re.match(r"([A-Z]{2,4}\d{3}[A-Z]?\d*)\S*\s+(.*)", loc or "")
    return (m.group(1), m.group(2)) if m else ("", loc or "")


def summarize(desc):
    """Teacher's own text, without Brightspace's link sections, cut to a short summary."""
    parts = [p.strip() for p in re.split(r"\n{3,}", desc or "") if p.strip()]
    teacher = [p for p in parts if not re.match(r"^(Materials|Quizzes|Assignments|Discussions|Content|Checklist|Surveys|View event)\b", p)]
    text = re.sub(r"\s+", " ", " ".join(teacher)).strip()
    if len(text) <= SUMMARY_CHARS:
        return text
    cut = text[:SUMMARY_CHARS]
    end = max(cut.rfind(". "), cut.rfind("? "), cut.rfind("! "))
    return cut[: end + 1] if end > 80 else cut.rsplit(" ", 1)[0] + "…"


def links(desc):
    urls = re.findall(r"https?://\S+", desc or "")
    view = next((u for u in urls if "/calendar/" in u), None)
    work = next((u for u in urls if "/calendar/" not in u), None)
    return work, view


def assignments(events):
    items = {}
    for e in events:
        title = e.get("SUMMARY", "").strip()
        if not title or title == "Class meeting" or title.endswith(" - Available"):
            continue
        kind = "closes" if title.endswith(" - Availability Ends") else "due"
        name = re.sub(r" - (Due|Availability Ends)$", "", title)
        when = parse_time(e.get("DTSTART"))
        if not when:
            continue
        code, course = short_course(e.get("LOCATION"))
        work, view = links(e.get("DESCRIPTION"))
        key = (name, course)
        # if an item has both a due date and a closing date, keep the due date
        if key in items and items[key]["kind"] == "due" and kind == "closes":
            continue
        items[key] = {
            "id": e.get("UID", title),
            "name": name,
            "code": code,
            "course": course,
            "kind": kind,
            "when": when,
            "summary": summarize(e.get("DESCRIPTION")),
            "link": work or view,
        }
    return sorted(items.values(), key=lambda a: a["when"])


# ---------- building the page ----------

def group(items, now):
    today = now.date()
    week_end = today + timedelta(days=7)
    groups = {"Due today": [], "Due tomorrow": [], "This week": []}
    for a in items:
        d = a["when"].date()
        if d == today:
            groups["Due today"].append(a)
        elif d == today + timedelta(days=1):
            groups["Due tomorrow"].append(a)
        elif today < d <= week_end:
            groups["This week"].append(a)
        # anything past due, or more than a week away, isn't shown
    return groups


def fmt_when(dt, today):
    t = dt.strftime("%I:%M %p").lstrip("0")
    if dt.date() == today:
        return f"Today, {t}"
    if dt.date() == today + timedelta(days=1):
        return f"Tomorrow, {t}"
    return f"{dt.strftime('%a %b')} {dt.day}, {t}"


COLORS = ["#2f6fdf", "#d9480f", "#7048e8", "#c2255c", "#0b7285", "#a16207", "#5c7cfa"]


def card(a, today, color):
    e = html.escape
    link = f'<a href="{e(a["link"])}" target="_blank" rel="noopener">Open in Brightspace</a>' if a["link"] else ""
    summ = f"<p>{e(a['summary'])}</p>" if a["summary"] else ""
    verb = "Closes" if a["kind"] == "closes" else "Due"
    return f"""<li class="card" data-id="{e(a['id'])}" style="--c:{color}">
<label class="tick"><input type="checkbox" aria-label="Mark {e(a['name'])} done"></label>
<div class="body"><div class="meta"><span class="course">{e(a['code'] or a['course'])}</span><span>{verb} {e(fmt_when(a['when'], today))}</span></div>
<h3>{e(a['name'])}</h3>{summ}{link}</div></li>"""


def build(items, now, source_label):
    today = now.date()
    courses = sorted({a["course"] for a in items})
    color = {c: COLORS[i % len(COLORS)] for i, c in enumerate(courses)}
    groups = group(items, now)
    sections = []
    for title, rows in groups.items():
        empty = f'<li class="empty">Nothing {title.lower().replace("this week", "else due this week")}.</li>'
        body = "".join(card(a, today, color[a["course"]]) for a in rows) or empty
        sections.append(f'<section class="g-{title.split()[0].lower()}"><h2>{title} <span>{len(rows)}</span></h2><ul>{body}</ul></section>')
    legend = "".join(f'<span style="--c:{color[c]}">{html.escape(c)}</span>' for c in courses)
    upcoming = sum(len(rows) for rows in groups.values())
    template = (HERE / "template.html").read_text(encoding="utf-8")
    return (template
            .replace("{{UPDATED}}", html.escape(now.strftime("%A, %B ") + str(now.day) + now.strftime(" at %I:%M %p").replace(" 0", " ")))
            .replace("{{SOURCE}}", html.escape(source_label))
            .replace("{{HEADLINE}}", f"{upcoming} due in the next 7 days" if upcoming != 1 else "1 due in the next 7 days")
            .replace("{{LEGEND}}", legend)
            .replace("{{SECTIONS}}", "".join(sections)))


def main():
    src = feed_source()
    try:
        text = read_feed(src)
    except Exception as ex:  # noqa: BLE001 - show a friendly message for any read failure
        where = "the Brightspace link" if re.match(r"(?i)^(https?|webcal)://", src) else src  # never print the private link
        print(f"Couldn't read the calendar feed from {where}:\n  {type(ex).__name__}")
        print("Put the Brightspace feed link (or the path to a downloaded feed.ics) in settings.json.")
        sys.exit(1)
    items = assignments(parse_events(text))
    now = datetime.now().astimezone()
    out = next((Path(a.split("=", 1)[1]) for a in sys.argv[1:] if a.startswith("--out=")), OUT)
    out.parent.mkdir(parents=True, exist_ok=True)
    label = "Brightspace link" if re.match(r"(?i)^(https?|webcal)://", src) else Path(src).name
    out.write_text(build(items, now, label), encoding="utf-8")
    print(f"Found {len(items)} assignments. Wrote {out}")
    if "--no-open" not in sys.argv:
        webbrowser.open(out.resolve().as_uri())


if __name__ == "__main__":
    main()
