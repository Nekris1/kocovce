#!/usr/bin/env python3
"""Stiahne aktuálne údaje z oficiálneho webu www.kocovce.sk a vygeneruje index.html.

Len štandardná knižnica Pythonu (3.9+). Ak niektorú časť nejde načítať alebo
spracovať, použije sa posledná úspešne overená verzia z data.json a stránka
zobrazí upozornenie.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

BASE = "https://www.kocovce.sk"
ROOT = Path(__file__).resolve().parent
TZ = ZoneInfo("Europe/Bratislava")
TODAY = dt.datetime.now(TZ).date()
UA = "Mozilla/5.0 (compatible; kocovce-kontakty-bot; +https://github.com/Nekris1/kocovce-kontakty)"

DAYS = ["Pondelok", "Utorok", "Streda", "Štvrtok", "Piatok", "Sobota", "Nedeľa"]
DAYS_SHORT = ["Po", "Ut", "St", "Št", "Pi", "So", "Ne"]
MONTHS = ["január", "február", "marec", "apríl", "máj", "jún", "júl", "august",
          "september", "október", "november", "december"]


# ---------------------------------------------------------------- utilities
def fetch(path: str) -> str:
    url = path if path.startswith("http") else BASE + path
    req = urllib.request.Request(url, headers={"User-Agent": UA})
    with urllib.request.urlopen(req, timeout=30) as r:
        body = r.read().decode("utf-8", errors="replace")
        if "--debug" in sys.argv:
            print(f"[debug] {url} -> {r.status} {len(body)} B: {re.sub(chr(10)+'|\\s+', ' ', body[:300])}", file=sys.stderr)
        return body


def text(fragment: str) -> str:
    fragment = re.sub(r"<(script|style)[^>]*>.*?</\1>", "", fragment, flags=re.S)
    fragment = re.sub(r"<br\s*/?>|</p>|</div>|</li>|</tr>|</h\d>|</td>", "\n", fragment)
    fragment = html.unescape(re.sub(r"<[^>]+>", " ", fragment))
    lines = [re.sub(r"[ \t\xa0]+", " ", ln).strip() for ln in fragment.split("\n")]
    return "\n".join(ln for ln in lines if ln)


def esc(s: str) -> str:
    return html.escape(s, quote=True)


def dash(s: str) -> str:
    return re.sub(r"\s*-\s*", " – ", s.strip())


def phones(raw: str) -> list[dict]:
    out = []
    for part in re.split(r"[,;/]\s*(?=[+0])", raw):
        d = re.sub(r"\D", "", part)
        if d.startswith("00"):
            d = d[2:]
        if d.startswith("421"):
            d = "0" + d[3:]
        if len(d) != 10:
            continue
        if d.startswith("09"):
            disp = f"{d[:4]} {d[4:7]} {d[7:]}"
        else:
            disp = f"{d[:3]} / {d[3:6]} {d[6:8]} {d[8:]}"
        out.append({"tel": "+421" + d[1:], "label": disp})
    return out


def sk_date(d: dt.date, weekday=True) -> str:
    s = f"{d.day}. {d.month}."
    return f"{DAYS_SHORT[d.weekday()]} {s}" if weekday else s


# ---------------------------------------------------------------- parsers
def parse_kontakty() -> dict:
    page = fetch("/kontakty.html")
    # Kontakty podľa agendy (tabuľka); mená zamestnancov zámerne nepreberáme.
    groups: dict[str, dict] = {}
    last = None
    for row in re.findall(r"<tr>(.*?)</tr>", page, flags=re.S):
        cells = re.findall(r'<td class="user_table_(?:paar_)?t">(.*?)</td>', row, flags=re.S)
        if len(cells) < 4:
            continue
        role = text(cells[0]).strip().replace("polatky", "poplatky")
        ph = phones(text(cells[2]))
        # len úradné adresy obce (osobné adresy iných úradov vynechávame)
        mails = [m for m in re.findall(r"mailto:([\w.+-]+@[\w.-]+)", row) if m.endswith("@kocovce.sk")]
        if not role and last:  # pokračovanie predchádzajúceho riadku (napr. stavebný úrad)
            last["phones"] += [p for p in ph if p not in last["phones"]]
            last["emails"] += [m for m in mails if m not in last["emails"]]
            continue
        if not role or (not ph and not mails):
            last = None
            continue
        key = mails[0] if mails else ph[0]["tel"]
        g = groups.setdefault(key, {"roles": [], "phones": [], "emails": []})
        if role not in g["roles"]:
            g["roles"].append(role)
        g["phones"] += [p for p in ph if p not in g["phones"]]
        g["emails"] += [m for m in mails if m not in g["emails"]]
        last = g
    contacts = list(groups.values())
    if len(contacts) < 4:
        raise ValueError("príliš málo kontaktov")

    # Úradné hodiny
    m = re.search(r"<h2>ÚRADNÉ HODINY</h2>(.*?)add_user_info\">(.*?)</div>", page, flags=re.S)
    if not m:
        raise ValueError("úradné hodiny nenájdené")
    hours = []
    for row in re.findall(r"<tr>(.*?)</tr>", m.group(1), flags=re.S):
        cells = [text(c) for c in re.findall(r"<td[^>]*>(.*?)</td>", row, flags=re.S)]
        cells = [c for c in cells if c]
        if cells and cells[0] in DAYS:
            hours.append({"day": cells[0], "parts": [dash(c) for c in cells[1:]]})
    if len(hours) < 4:
        raise ValueError("úradné hodiny neúplné")
    note = " ".join(text(p) for p in re.findall(r"<p>(.*?)</p>", m.group(1), flags=re.S))
    upd = re.search(r"Aktualizované\s*([\d.]+)", text(m.group(2)))
    return {"contacts": contacts, "hours": hours, "hours_note": note,
            "hours_updated": upd.group(1) if upd else ""}


def parse_posta() -> dict:
    t = text(fetch("/oznamy/posta--oznamy.html"))
    hours = []
    for ln in t.split("\n"):
        m = re.match(r"(pondelok|utorok|streda|štvrtok|piatok|sobota|nedeľa)\s*-\s*(.+)", ln, re.I)
        if m:
            val = re.sub(r"\s*hod\.?\s*$", "", m.group(2)).replace(" do ", " - ")
            hours.append({"day": m.group(1).capitalize(), "parts": [dash(x) for x in val.split(",")]})
    if len(hours) < 4:
        raise ValueError("hodiny pošty nenájdené")
    since = re.search(r"od\s*(\d{1,2}\.\d{1,2}\.\d{4})", t)
    # mimoriadne zmeny – len tie, ktoré sa týkajú dneška alebo budúcnosti
    extra = []
    for ln in t.split("\n"):
        m = re.search(r"(\d{1,2})\.(\d{1,2})\.(\d{4})", ln)
        if m and re.match(r"d[ňn]a", ln, re.I):
            d = dt.date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
            if d >= TODAY:
                extra.append({"date": d.isoformat(), "text": dash(re.sub(r"^d[ňn]a\s*", "", ln, flags=re.I))})
    return {"hours": hours, "since": since.group(1) if since else "", "extra": extra}


def parse_odpad() -> dict:
    events = []
    months = []
    y, mth = TODAY.year, TODAY.month
    for _ in range(2):
        page = fetch(f"/odpadove-hospodarstvo-0/mid/442545/md1/{mth}/md2/{y}/.html")
        legend = dict(re.findall(r'id="legend-text-442545-(\d+)" class="legend-text">([^<]+)<', page))
        if not legend:
            raise ValueError("legenda kalendára nenájdená")
        found = 0
        for m in re.finditer(r'md4/(\d{4}-\d\d-\d\d)/\.html"[^>]*>\d+</a><div class="color-container">(.*?)</div>',
                             page, flags=re.S):
            d = dt.date.fromisoformat(m.group(1))
            kinds = [html.unescape(legend[i]).strip() for i in re.findall(r"legend-text-442545-(\d+)", m.group(2)) if i in legend]
            found += 1
            if d >= TODAY:
                for k in kinds:
                    events.append({"date": d.isoformat(), "kind": k})
        months.append({"year": y, "month": mth, "published": found > 0})
        y, mth = (y + 1, 1) if mth == 12 else (y, mth + 1)
    if not any(mo["published"] for mo in months):
        raise ValueError("kalendár vývozu prázdny")

    t = text(fetch("/odpadove-hospodarstvo-0.html"))
    m = re.search(r"zberné miesto(.*?)je otvorené nasledovne:\s*(.*?)\nZverejnené", t, flags=re.S | re.I)
    if not m:
        raise ValueError("zberné miesto nenájdené")
    zb = re.sub(r"\s+", " ", m.group(2)).strip()
    return {"events": events, "months": months, "zberne": zb}


def parse_oznamy() -> dict:
    xml = fetch("/get_rss.php?id=1_atom_2031")  # Oznamy – Aktuálne oznamy
    ns = {"a": "http://www.w3.org/2005/Atom"}
    root = ET.fromstring(xml)
    items = []
    for e in root.findall("a:entry", ns):
        link = e.find("a:link[@rel='alternate']", ns)
        href = link.get("href") if link is not None else ""
        if not href.startswith(BASE):
            continue
        summary = re.sub(r"\s+", " ", (e.findtext("a:summary", "", ns) or "")).strip()
        if len(summary) > 170:
            summary = summary[:170].rsplit(" ", 1)[0] + "…"
        items.append({"title": (e.findtext("a:title", "", ns) or "").strip(),
                      "date": (e.findtext("a:published", "", ns) or "")[:10],
                      "href": href, "summary": summary})
    items.sort(key=lambda i: i["date"], reverse=True)
    if not items:
        raise ValueError("žiadne oznamy")
    return {"items": items[:6]}


# ---------------------------------------------------------------- renderers
def r_hours(rows: list[dict]) -> str:
    present = {r["day"] for r in rows}
    out = []
    for r in rows:
        parts = r["parts"]
        cls = ""
        if parts and "nestránkový" in parts[0].lower():
            cls = ' class="off"'
        out.append(f"<tr><th>{esc(r['day'])}</th><td{cls}>{'<br>'.join(esc(p) for p in parts) or '—'}</td></tr>")
    if "Sobota" not in present and "Nedeľa" not in present:
        out.append('<tr><th>So – Ne</th><td class="off">zatvorené</td></tr>')
    return "\n".join(out)


def r_contacts(contacts: list[dict]) -> str:
    out = []
    for c in contacts:
        roles = ", ".join(c["roles"])
        roles = roles[:1].upper() + roles[1:]
        if roles.lower() == "stavebný úrad":
            roles += " (Spoločný úrad samosprávy Nové Mesto n/V)"
        links = [f'<a href="tel:{p["tel"]}">{esc(p["label"])}</a>' for p in c["phones"]]
        links += [f'<a href="mailto:{esc(m)}">{esc(m)}</a>' for m in c["emails"]]
        out.append(f'<li><span class="role">{esc(roles)}</span><span class="links">{"".join(links)}</span></li>')
    return "\n".join(out)


def r_odpad(o: dict) -> str:
    if not o["events"]:
        return '<li class="empty">Najbližšie termíny zatiaľ nie sú v kalendári obce zverejnené.</li>'
    out = []
    for ev in o["events"][:10]:
        d = dt.date.fromisoformat(ev["date"])
        kind = ev["kind"].capitalize() if ev["kind"].isupper() else ev["kind"]
        kind = re.sub(r"^Trojzber", "Trojzber", kind.replace("TROJZBER", "Trojzber"))
        today = ' <span class="tag">dnes</span>' if d == TODAY else ""
        out.append(f'<li><span class="d">{sk_date(d)}</span><span>{esc(kind)}{today}</span></li>')
    return "\n".join(out)


def r_months_note(o: dict) -> str:
    missing = [f"{MONTHS[m['month'] - 1]} {m['year']}" for m in o["months"] if not m["published"]]
    if not missing:
        return ""
    return f'<p class="src">Kalendár na {", ".join(missing)} obec zatiaľ nezverejnila.</p>'


def r_posta_extra(p: dict) -> str:
    if not p["extra"]:
        return ""
    items = "".join(f"<li>{esc(e['text'])}</li>" for e in p["extra"])
    return f'<div class="alert"><strong>Mimoriadne zmeny</strong><ul>{items}</ul></div>'


def r_oznamy(o: dict) -> str:
    out = []
    for i in o["items"]:
        try:
            d = dt.date.fromisoformat(i["date"])
            ds = f"{d.day}. {d.month}. {d.year}"
        except ValueError:
            ds = ""
        out.append(f'<li><a class="news" href="{esc(i["href"])}"><span class="nd">{ds}</span>'
                   f'<span class="nt">{esc(i["title"])}</span><span class="ns">{esc(i["summary"])}</span></a></li>')
    return "\n".join(out)


# ---------------------------------------------------------------- main
def main() -> int:
    data_file = ROOT / "data.json"
    prev = json.loads(data_file.read_text("utf-8")) if data_file.exists() else {}
    data, stale = {}, []
    for key, fn in [("kontakty", parse_kontakty), ("posta", parse_posta),
                    ("odpad", parse_odpad), ("oznamy", parse_oznamy)]:
        try:
            data[key] = fn()
            data[key]["verified"] = TODAY.isoformat()
        except Exception as e:  # noqa: BLE001
            print(f"[varovanie] {key}: {e}", file=sys.stderr)
            if key not in prev:
                print(f"[chyba] {key}: žiadna predchádzajúca verzia", file=sys.stderr)
                return 1
            data[key] = prev[key]
            stale.append(key)
    # staré termíny odpadu z predchádzajúcej verzie odfiltrujeme
    data["odpad"]["events"] = [e for e in data["odpad"]["events"] if e["date"] >= TODAY.isoformat()]
    data["posta"]["extra"] = [e for e in data["posta"]["extra"] if e["date"] >= TODAY.isoformat()]
    data["checked"] = TODAY.isoformat()
    data["stale"] = stale

    names = {"kontakty": "kontakty a úradné hodiny", "posta": "pošta", "odpad": "odpad", "oznamy": "oznamy"}
    warning = ""
    if stale:
        def skd(iso):
            d = dt.date.fromisoformat(iso)
            return f"{d.day}. {d.month}. {d.year}"
        lst = ", ".join(f"{names[k]} (naposledy overené {skd(data[k]['verified'])})" for k in stale)
        warning = (f'<div class="alert" role="status"><strong>Niektoré údaje sa pri poslednej kontrole nepodarilo '
                   f'overiť:</strong> {esc(lst)}. Overte ich na <a href="{BASE}/">kocovce.sk</a>.</div>')

    k, p, o, n = data["kontakty"], data["posta"], data["odpad"], data["oznamy"]
    repl = {
        "CHECKED": f"{TODAY.day}. {TODAY.month}. {TODAY.year}",
        "STALE_WARNING": warning,
        "CONTACTS": r_contacts(k["contacts"]),
        "OFFICE_HOURS": r_hours(k["hours"]),
        "OFFICE_NOTE": esc(k["hours_note"]),
        "OFFICE_UPDATED": esc(k["hours_updated"]),
        "POST_HOURS": r_hours(p["hours"]),
        "POST_SINCE": esc(p["since"]),
        "POST_EXTRA": r_posta_extra(p),
        "WASTE": r_odpad(o),
        "WASTE_NOTE": r_months_note(o),
        "WASTE_DEPOT": esc(o["zberne"]),
        "NEWS": r_oznamy(n),
    }
    tpl = (ROOT / "template.html").read_text("utf-8")
    out = re.sub(r"\{\{(\w+)\}\}", lambda m: repl[m.group(1)], tpl)
    (ROOT / "index.html").write_text(out, "utf-8")
    data_file.write_text(json.dumps(data, ensure_ascii=False, indent=1) + "\n", "utf-8")
    print(f"OK {TODAY} – zastarané: {stale or 'nič'}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
