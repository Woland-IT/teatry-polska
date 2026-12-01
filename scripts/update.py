#!/usr/bin/env python3
"""Aktualizuje data/shows.json i data/shows.csv: spektakle teatralne, opery,
balety i musicale w największych polskich miastach.

Źródła (tylko publiczne strony, bez kluczy API, sama biblioteka standardowa):
  * e-teatr.pl (Instytut Teatralny) – repertuar teatrów per województwo,
    miesiąc po miesiącu; miasto teatru ustalamy z adresu na stronie spektaklu
    (wynik w data/venues.json, żeby nie pytać ponownie),
  * bezpośrednio opery: Teatr Wielki – Opera Narodowa, Opera Wrocławska,
    Teatr Wielki w Poznaniu, Opera Śląska (Bytom) – dają rodzaj (opera/balet)
    i repertuar na kilka miesięcy do przodu.

Jeśli któreś źródło zawiedzie, zostają jego poprzednie (przyszłe) wydarzenia.
"""
import csv
import datetime as dt
import html
import json
import os
import re
import sys
import time
import urllib.parse
import urllib.request
from zoneinfo import ZoneInfo

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
JSON_PATH = os.path.join(DATA, "shows.json")
CSV_PATH = os.path.join(DATA, "shows.csv")
VENUES_PATH = os.path.join(DATA, "venues.json")

TZ = ZoneInfo("Europe/Warsaw")
MONTHS_AHEAD = 2  # bieżący miesiąc + 2 kolejne
DELAY = 1.0
UA = ("Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) "
      "Chrome/124.0 Safari/537.36 teatry-polska (+https://github.com/Woland-IT/teatry-polska)")

GZM = ["Katowice", "Chorzów", "Bytom", "Sosnowiec", "Gliwice", "Zabrze", "Ruda Śląska",
       "Siemianowice Śląskie", "Świętochłowice", "Mysłowice", "Piekary Śląskie",
       "Dąbrowa Górnicza", "Będzin", "Tychy", "Czeladź"]

CITIES = [
    {"id": "warszawa", "name": "Warszawa", "province": (5, "Mazowieckie"), "localities": ["Warszawa"]},
    {"id": "krakow", "name": "Kraków", "province": (13, "Małopolskie"), "localities": ["Kraków"]},
    {"id": "wroclaw", "name": "Wrocław", "province": (9, "Dolnośląskie"), "localities": ["Wrocław"]},
    {"id": "lodz", "name": "Łódź", "province": (15, "Łódzkie"), "localities": ["Łódź"]},
    {"id": "poznan", "name": "Poznań", "province": (7, "Wielkopolskie"), "localities": ["Poznań"]},
    {"id": "trojmiasto", "name": "Trójmiasto", "province": (3, "Pomorskie"), "localities": ["Gdańsk", "Gdynia", "Sopot"]},
    {"id": "katowice", "name": "Katowice i okolice", "province": (12, "Śląskie"), "localities": GZM},
    {"id": "szczecin", "name": "Szczecin", "province": (4, "Zachodniopomorskie"), "localities": ["Szczecin"]},
]

TYPES = [
    {"id": "teatr", "name": "Teatr"},
    {"id": "opera", "name": "Opera"},
    {"id": "balet", "name": "Balet i taniec"},
    {"id": "musical", "name": "Musical i operetka"},
]

# Teatry z e-teatr.pl, które mają osobne źródło (bezpośrednio ze strony opery).
DIRECT_VENUES = {
    (5, "Teatr Wielki - Opera Narodowa"): "tw-on",
    (9, "Opera Wrocławska"): "opera-wroclawska",
    (7, "Teatr Wielki im. Stanisława Moniuszki"): "opera-poznan",
    (12, "Opera Śląska"): "opera-slaska",
}

OPERA_VENUES = {
    "Teatr Wielki - Opera Narodowa", "Warszawska Opera Kameralna", "Polska Opera Królewska",
    "Opera Krakowska w Krakowie", "Opera Wrocławska", "Teatr Wielki",
    "Teatr Wielki im. Stanisława Moniuszki", "Opera Bałtycka w Gdańsku", "Opera Śląska",
    "Opera na Zamku w Szczecinie", "Opera Nova",
}
MUSICAL_VENUES = {
    "Teatr Muzyczny Roma", "Teatr Syrena", "Broadway w Polsce", "Teatr Muzyczny Capitol",
    "Teatr Muzyczny", "Teatr Muzyczny im. Danuty Baduszkowej", "Teatr Rozrywki",
    "Krakowski Teatr Variete", "Gliwicki Teatr Muzyczny",
}
DANCE_VENUES = {
    "B'cause Dance Company", "Polski Teatr Tańca", "Krakowski Teatr Tańca",
    "Wrocławski Teatr Pantomimy im. Henryka Tomaszewskiego",
    "Bytomski Teatr Tańca i Ruchu Rozbark", "Śląski Teatr Tańca",
}
BALLET_WORDS = ["balet", "dziadek do orzechów", "jezioro łabędzie", "śpiąca królewna", "giselle",
                "coppelia", "coppélia", "bajadera", "korsarz", "don kichot", "sylfidy",
                "grek zorba", "bolero", "harnasie", "pan twardowski"]
OPERETTA_WORDS = ["operetk", "musical", "zemsta nietoperza", "księżniczka czardasza",
                  "wesoła wdówka", "baron cygański", "kraina uśmiechu", "hrabina marica"]

MONTHS_GEN = {"stycznia": 1, "lutego": 2, "marca": 3, "kwietnia": 4, "maja": 5, "czerwca": 6,
              "lipca": 7, "sierpnia": 8, "września": 9, "października": 10, "listopada": 11,
              "grudnia": 12}


def log(*a):
    print(*a, file=sys.stderr, flush=True)


_last = [0.0]


def fetch(url, data=None, headers=None, tries=3):
    wait = DELAY - (time.time() - _last[0])
    if wait > 0:
        time.sleep(wait)
    h = {"User-Agent": UA, "Accept-Language": "pl,en;q=0.5"}
    h.update(headers or {})
    body = urllib.parse.urlencode(data).encode() if data is not None else None
    err = None
    for i in range(tries):
        try:
            req = urllib.request.Request(url, data=body, headers=h)
            with urllib.request.urlopen(req, timeout=40) as r:
                _last[0] = time.time()
                return r.read().decode("utf-8", errors="replace")
        except Exception as e:  # noqa: BLE001
            err = e
            _last[0] = time.time()
            time.sleep(3 * (i + 1))
    raise RuntimeError(f"{url}: {err}")


def clean(s):
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", html.unescape(s)).strip()


def month_list(today):
    y, m = today.year, today.month
    out = []
    for _ in range(MONTHS_AHEAD + 1):
        out.append((y, m))
        m += 1
        if m == 13:
            y, m = y + 1, 1
    return out


def horizon_end(today):
    y, m = month_list(today)[-1]
    nxt = dt.date(y + (m == 12), m % 12 + 1, 1)
    return nxt - dt.timedelta(days=1)


def ev(date, time_, title, venue, city, type_, url, source):
    return {"date": date, "time": time_ or "", "title": title, "venue": venue, "city": city,
            "type": type_, "url": url, "source": source}


# ---------------------------------------------------------------- e-teatr.pl
def eteatr_month(pid, pname, y, m):
    py, pm = (y, m - 1) if m > 1 else (y - 1, 12)
    raw = fetch("https://e-teatr.pl/eteatr/seans/show-repertoires",
                data={"current_month": pm, "current_year": py, "show_type": 1,
                      "province_id": pid, "province_name": pname},
                headers={"X-Requested-With": "XMLHttpRequest",
                         "Referer": "https://e-teatr.pl/"})
    page = json.loads(raw).get("show_repertoires", "")
    rows = []
    for li in re.findall(r"<li>(.*?)</li>", page, re.S):
        d = re.search(r'calendar-date">\s*<strong>(\d\d)\.(\d\d)\.(\d{4})</strong>\s*(?:<small>(\d\d:\d\d)</small>)?', li)
        a = re.search(r'<a href="([^"]+)"><strong>(.*?)</strong></a>', li, re.S)
        loc = re.search(r'calendar-location">(.*?)</div>', li, re.S)
        if not (d and a and loc):
            continue
        rows.append({"date": f"{d.group(3)}-{d.group(2)}-{d.group(1)}", "time": d.group(4) or "",
                     "title": clean(a.group(2)), "url": urllib.parse.urljoin("https://e-teatr.pl/", a.group(1)),
                     "venue": clean(loc.group(1))})
    return rows


ALL_LOCALITIES = []  # uzupełniane w main()


def eteatr_city_of(show_url):
    page = fetch(show_url)
    adr = re.search(r"<address[^>]*>(.*?)</address>", page, re.S)
    if not adr:
        return None
    txt = clean(adr.group(1))
    m = re.search(r"\d{2}\s*[-–]\s*\d{3}\s+([A-ZĄĆĘŁŃÓŚŹŻ][\wąćęłńóśźżĄĆĘŁŃÓŚŹŻ\-]*(?: [A-ZĄĆĘŁŃÓŚŹŻ][\wąćęłńóśźżĄĆĘŁŃÓŚŹŻ\-]*)?)", txt)
    if m:
        found = m.group(1).strip()
        if found not in ALL_LOCALITIES and found.split(" ")[0] in ALL_LOCALITIES:
            found = found.split(" ")[0]
        return found
    for loc in sorted(ALL_LOCALITIES, key=len, reverse=True):
        if re.search(r"(?<!\w)" + re.escape(loc) + r"(?!\w)", txt):
            return loc
    return None


def classify_venue(venue, title):
    t = title.lower()
    if venue in DANCE_VENUES:
        return "balet"
    if venue in MUSICAL_VENUES:
        return "musical"
    if venue in OPERA_VENUES:
        if any(w in t for w in BALLET_WORDS):
            return "balet"
        if any(w in t for w in OPERETTA_WORDS):
            return "musical"
        return "opera"
    return "teatr"


def source_eteatr(city, months, venues):
    pid, pname = city["province"]
    rows = []
    for y, m in months:
        rows += eteatr_month(pid, pname, y, m)
    if not rows:
        raise RuntimeError("e-teatr: brak pozycji")
    first_url = {}
    for r in rows:
        first_url.setdefault(r["venue"], r["url"])
    for venue, url in first_url.items():
        key = f"{pid}|{venue}"
        if venues.get(key, {}).get("city"):
            continue
        try:
            c = eteatr_city_of(url)
        except Exception as e:  # noqa: BLE001
            log("  adres nieustalony:", venue, e)
            c = None
        venues[key] = {"city": c, "checked": dt.date.today().isoformat(), "sample": url}
        log(f"  {venue} -> {c}")
    out = []
    for r in rows:
        if (pid, r["venue"]) in DIRECT_VENUES:
            r["_direct"] = DIRECT_VENUES[(pid, r["venue"])]
        c = venues.get(f"{pid}|{r['venue']}", {}).get("city")
        if c not in city["localities"]:
            continue
        e = ev(r["date"], r["time"], r["title"], r["venue"], c,
               classify_venue(r["venue"], r["title"]), r["url"], "eteatr-" + city["id"])
        if "_direct" in r:
            e["_direct"] = r["_direct"]
        out.append(e)
    return out


# ------------------------------------------------------------ opery bezpośrednio
def keep_label(label):
    l = (label or "").lower()
    return any(k in l for k in ("opera", "balet", "operetk", "musical", "spektakl", "taniec"))


def type_from_label(label, default="opera"):
    l = (label or "").lower()
    if "balet" in l or "taniec" in l:
        return "balet"
    if "operetk" in l or "musical" in l or "spektakl muzyczny" in l:
        return "musical"
    if "opera" in l:
        return "opera"
    return default


def source_twon(months):
    out = []
    for y, m in months:
        page = fetch(f"https://teatrwielki.pl/kalendarium/data/{y}/{m:02d}/")
        for it in page.split('<li class="data-event event')[1:]:
            a = re.search(r'<h3>\s*<a[^>]*href="([^"]*/termin/(\d{4}-\d\d-\d\d)_(\d\d)-(\d\d)/)"[^>]*>(.*?)</a>', it, re.S)
            cat = re.search(r'class="category">([^<]*)', it)
            hall = re.search(r'class="hall">(.*?)</span>', it, re.S)
            if not a or not cat or not keep_label(cat.group(1)):
                continue
            venue = "Teatr Wielki – Opera Narodowa" + (", " + clean(hall.group(1)) if hall else "")
            out.append(ev(a.group(2), f"{a.group(3)}:{a.group(4)}", clean(a.group(5)), venue, "Warszawa",
                          type_from_label(cat.group(1)), urllib.parse.urljoin("https://teatrwielki.pl/", a.group(1)),
                          "tw-on"))
    if not out:
        raise RuntimeError("TW-ON: brak pozycji")
    return out


def source_wroclaw(months):
    page = fetch("https://www.opera.wroclaw.pl/pl/repertuar")
    out = []
    for it in page.split('class="performance-item"')[1:]:
        a = re.search(r'performance-item__title[^>]*>\s*<a href="([^"]+\?date=(\d{4}-\d\d-\d\d)T(\d\d:\d\d))"[^>]*>(.*?)</a>', it, re.S)
        lab = re.search(r'performance-item__label">(.*?)</div>', it, re.S)
        if not a or not lab or not keep_label(clean(lab.group(1))):
            continue
        out.append(ev(a.group(2), a.group(3), clean(a.group(4)), "Opera Wrocławska", "Wrocław",
                      type_from_label(clean(lab.group(1))), html.unescape(a.group(1)), "opera-wroclawska"))
    if not out:
        raise RuntimeError("Opera Wrocławska: brak pozycji")
    return out


def source_poznan(months):
    page = fetch("https://opera.poznan.pl/pl/repertuar")
    out = []
    for it in page.split("js-reportaire-item reportaile-item")[1:]:
        d = re.search(r'date__title">\s*(\d\d)\.(\d\d)\.(\d{4})', it)
        tm = re.search(r'date__info">\s*\S+\s+(\d\d:\d\d)', it)
        a = re.search(r'href="([^"]+)"\s*class="reportaile-item__name"', it)
        t = re.search(r'name__title">(.*?)</div>', it, re.S)
        info = re.search(r'name__info">\s*<small>(.*?)</small>', it, re.S)
        pl = re.search(r'data-tippy-content="([^"]*)"', it)
        label = clean(info.group(1)) if info else ""
        if not (d and a and t) or not keep_label(label):
            continue
        venue = "Teatr Wielki w Poznaniu" + (", " + clean(pl.group(1)) if pl else "")
        out.append(ev(f"{d.group(3)}-{d.group(2)}-{d.group(1)}", tm.group(1) if tm else "", clean(t.group(1)),
                      venue, "Poznań", type_from_label(label),
                      urllib.parse.urljoin("https://opera.poznan.pl/", a.group(1)), "opera-poznan"))
    if not out:
        raise RuntimeError("Opera Poznań: brak pozycji")
    return out


def source_slaska(months):
    out = []
    for cat_id, slug in ((4, "opera"), (1, "balet"), (3, "operetka"), (5, "musical")):
        for y, m in months:
            page = fetch(f"https://opera-slaska.pl/repertuar/category/{cat_id}/{slug}/month/{y}-{m:02d}")
            for it in page.split('class="repertoire_item')[1:]:
                d = re.search(r'class="nr">\s*(\d{1,2})\s+(\w+)\s+(\d{4})', it)
                a = re.search(r'class="repertoire_title" href="([^"]+)">(.*?)</a>', it, re.S)
                h = re.search(r'repertoire_hour">.*?highlight">(\d{1,2}:\d\d)', it, re.S)
                pl = re.search(r'repertoire_place">.*?highlight">(.*?)</span>', it, re.S)
                if not (d and a) or d.group(2).lower() not in MONTHS_GEN:
                    continue
                date = f"{d.group(3)}-{MONTHS_GEN[d.group(2).lower()]:02d}-{int(d.group(1)):02d}"
                place = clean(pl.group(1)) if pl else "Bytom, Opera Śląska"
                cityname = place.split(",")[0].strip() or "Bytom"
                venue = ", ".join(x.strip() for x in place.split(",")[1:]) or "Opera Śląska"
                out.append(ev(date, h.group(1) if h else "", clean(a.group(2)), venue, cityname,
                              type_from_label(slug), urllib.parse.urljoin("https://opera-slaska.pl/", a.group(1)),
                              "opera-slaska"))
    if not out:
        raise RuntimeError("Opera Śląska: brak pozycji")
    return out


DIRECT = [
    ("tw-on", "Teatr Wielki – Opera Narodowa (teatrwielki.pl)", "warszawa", source_twon),
    ("opera-wroclawska", "Opera Wrocławska (opera.wroclaw.pl)", "wroclaw", source_wroclaw),
    ("opera-poznan", "Teatr Wielki w Poznaniu (opera.poznan.pl)", "poznan", source_poznan),
    ("opera-slaska", "Opera Śląska w Bytomiu (opera-slaska.pl)", "katowice", source_slaska),
]


# ---------------------------------------------------------------------- main
def load_json(path, default):
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except Exception:  # noqa: BLE001
        return default


def main():
    now = dt.datetime.now(TZ)
    today = now.date()
    months = month_list(today)
    end = horizon_end(today)
    prev = load_json(JSON_PATH, {})
    prev_events = prev.get("events", [])
    prev_sources = {s["id"]: s for s in prev.get("sources", [])}
    venues = load_json(VENUES_PATH, {})
    ALL_LOCALITIES[:] = [l for c in CITIES for l in c["localities"]]

    by_source, sources = {}, []

    def run(sid, name, city_id, fn):
        try:
            evs = fn()
            for e in evs:
                e["city_id"] = city_id
            by_source[sid] = evs
            sources.append({"id": sid, "name": name, "city_id": city_id, "ok": True,
                            "updated_at": now.isoformat(timespec="seconds")})
            log(f"OK   {sid}: {len(evs)}")
        except Exception as e:  # noqa: BLE001
            old = [x for x in prev_events if x.get("source") == sid]
            by_source[sid] = old
            p = prev_sources.get(sid, {})
            sources.append({"id": sid, "name": name, "city_id": city_id, "ok": False,
                            "updated_at": p.get("updated_at"), "error": str(e)[:200]})
            log(f"FAIL {sid}: {e} (zostawiam {len(old)} poprzednich)")

    for c in CITIES:
        run("eteatr-" + c["id"], f"e-teatr.pl – repertuar ({c['province'][1].lower()})", c["id"],
            lambda c=c: source_eteatr(c, months, venues))
    for sid, name, cid, fn in DIRECT:
        run(sid, name, cid, lambda fn=fn: fn(months))

    direct_ok = {sid for sid, *_ in DIRECT if by_source.get(sid)}
    events, seen = [], set()
    for sid, evs in by_source.items():
        for e in evs:
            if e.get("_direct") in direct_ok:
                continue
            e.pop("_direct", None)
            if not (today.isoformat() <= e["date"] <= end.isoformat()):
                continue
            key = (e["date"], e["time"], e["title"].lower(), e["venue"].lower())
            if key in seen:
                continue
            seen.add(key)
            events.append(e)
    events.sort(key=lambda e: (e["date"], e["time"] or "99:99", e["title"].lower()))

    stale = {s["city_id"] for s in sources if not s["ok"]}
    cities = []
    for c in CITIES:
        ce = [e for e in events if e["city_id"] == c["id"]]
        cities.append({"id": c["id"], "name": c["name"], "localities": c["localities"], "count": len(ce),
                       "counts_by_type": {t["id"]: sum(1 for e in ce if e["type"] == t["id"]) for t in TYPES},
                       "stale": c["id"] in stale})

    out = {"updated_at": now.isoformat(timespec="seconds"), "date_from": today.isoformat(),
           "date_to": end.isoformat(), "count": len(events), "types": TYPES, "cities": cities,
           "sources": sources, "events": events}

    os.makedirs(DATA, exist_ok=True)
    # Nie zmieniaj pliku, jeśli zmieniła się tylko data aktualizacji.
    def core(d):
        return json.dumps({k: v for k, v in d.items() if k not in ("updated_at", "sources")}, sort_keys=True)
    if prev and core(prev) == core(out) and all(s["ok"] for s in sources):
        log("Dane bez zmian.")
    else:
        with open(JSON_PATH, "w", encoding="utf-8") as f:
            json.dump(out, f, ensure_ascii=False, indent=1)
            f.write("\n")
        with open(CSV_PATH, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f, lineterminator="\n")
            w.writerow(["date", "time", "city_id", "city", "title", "venue", "type", "url", "source"])
            for e in events:
                w.writerow([e["date"], e["time"], e["city_id"], e["city"], e["title"], e["venue"],
                            e["type"], e["url"], e["source"]])
    with open(VENUES_PATH, "w", encoding="utf-8") as f:
        json.dump(dict(sorted(venues.items())), f, ensure_ascii=False, indent=1)
        f.write("\n")

    log(f"Razem: {len(events)} ({today} – {end})")
    for c in cities:
        log(f"  {c['name']}: {c['count']} {c['counts_by_type']}{' (stare dane)' if c['stale'] else ''}")
    if not any(s["ok"] for s in sources):
        sys.exit(1)


if __name__ == "__main__":
    main()
