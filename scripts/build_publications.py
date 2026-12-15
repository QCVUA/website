#!/usr/bin/env python3
"""Build the group publication page.

Which papers: the DOIs on each person's public ORCID record, plus the works
OpenAlex attributes to that ORCID from `openalex_since` on (catches papers not
yet on ORCID; set it after any year where OpenAlex merged a namesake).
Details (authors, journal, volume, pages): OpenAlex, looked up by DOI.

Reads data/config.json and writes docs/index.html, a self-contained page for
embedding in Google Sites. Optional TOC graphics: docs/toc/<doi, / -> _>.png
(or .jpg/.gif/.webp).

Usage: python3 scripts/build_publications.py [--report]   (from any directory)
"""
import html
import json
import subprocess
import sys
import time
import urllib.parse
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CONFIG = ROOT / "data" / "config.json"
OUT = ROOT / "docs" / "index.html"
TOC_DIR = ROOT / "docs" / "toc"
OPENALEX = "https://api.openalex.org/works"
ORCID = "https://pub.orcid.org/v3.0/{}/works"
SELECT = ("id,doi,title,publication_year,publication_date,type,authorships,"
          "primary_location,biblio")
PARTICLES = {"van", "von", "de", "der", "den", "del", "della", "di", "du", "la", "le", "ten", "ter"}


def get(url):
    # curl rather than urllib: urllib drops some chunked OpenAlex responses.
    cmd = ["curl", "-sS", "--fail-with-body", "--retry", "4", "--max-time", "120",
           "-A", "group-publication-list", "-H", "Accept: application/json", url]
    r = subprocess.run(cmd, capture_output=True)
    if r.returncode:
        sys.exit(f"request failed ({r.returncode}): {url}\n{r.stderr.decode()}\n{r.stdout[:400]!r}")
    return json.loads(r.stdout)


def openalex(filter_expr):
    # Page-number paging: cursor paging needs an API key.
    works, page = [], 1
    while True:
        q = urllib.parse.urlencode({"filter": filter_expr, "per_page": 200,
                                    "page": page, "select": SELECT})
        d = get(f"{OPENALEX}?{q}")
        works += d["results"]
        if not d["results"] or len(works) >= d["meta"]["count"]:
            return works
        page += 1


def openalex_by_doi(dois):
    dois = sorted(dois)
    out = []
    for i in range(0, len(dois), 25):
        out += openalex("doi:" + "|".join(dois[i:i + 25]))
    return out


def orcid_dois(orcid):
    groups = get(ORCID.format(orcid))["group"]
    # Some ORCID entries hold two DOIs in one field or a URL prefix.
    raw = " ".join(e["external-id-value"] for g in groups
                   for e in g["external-ids"]["external-id"] if e["external-id-type"] == "doi")
    return {d.lower().removeprefix("https://doi.org/").rstrip(".")
            for d in raw.split() if "10." in d and d.lower().lstrip("htpsdoi.org/:").startswith("10.")}


def doi_of(w):
    return (w.get("doi") or "").replace("https://doi.org/", "").lower()


def short_name(name):
    parts = name.replace(".", ". ").split()
    if len(parts) < 2:
        return name
    i = len(parts) - 1
    while i > 1 and parts[i - 1].lower() in PARTICLES:
        i -= 1
    initials = " ".join(p[0] + "." for p in parts[:i] if p[0].isalpha())
    return f"{initials} {' '.join(parts[i:])}"


def norm_title(t):
    return "".join(c for c in (t or "").lower() if c.isalnum())


def citation(w):
    src = (w.get("primary_location") or {}).get("source") or {}
    b = w.get("biblio") or {}
    pages = b.get("first_page") or ""
    if pages and b.get("last_page") and b["last_page"] != pages:
        pages = f"{pages}–{b['last_page']}"
    return src.get("display_name") or "", b.get("volume") or "", pages


def toc_image(doi):
    key = doi.replace("/", "_")
    for ext in ("png", "jpg", "jpeg", "gif", "webp"):
        if doi and (TOC_DIR / f"{key}.{ext}").exists():
            return f"toc/{key}.{ext}"
    return None


def collect(cfg, report):
    pool = {}
    for p in cfg["people"]:
        dois = orcid_dois(p["orcid"])
        found = openalex_by_doi(dois)
        recent = openalex(f"authorships.author.orcid:{p['orcid']},"
                          f"publication_year:>{p['openalex_since'] - 1}")
        new = [w for w in recent if doi_of(w) not in dois]
        if report:
            missing = dois - {doi_of(w) for w in found}
            print(f"{p['name']}: ORCID {len(dois)} DOIs, {len(found)} found in OpenAlex, "
                  f"{len(new)} extra from OpenAlex since {p['openalex_since']}", file=sys.stderr)
            for d in sorted(missing):
                print(f"  ORCID DOI not in OpenAlex: {d}", file=sys.stderr)
            for w in sorted(new, key=lambda w: w["publication_year"]):
                print(f"  OpenAlex only: {w['publication_year']} {(w['title'] or '')[:70]} {doi_of(w)}",
                      file=sys.stderr)
        for w in found + new:
            pool[w["id"]] = w
    if cfg.get("extra_dois"):
        for w in openalex_by_doi({d.lower() for d in cfg["extra_dois"]}):
            pool[w["id"]] = w
    return list(pool.values())


def keep(works, cfg):
    types = set(cfg["types"])
    bad_src = set(cfg.get("exclude_source_types", []))
    excl = {d.lower() for d in cfg.get("exclude_dois", [])}
    bad_words = [s.lower() for s in cfg.get("exclude_title_words", [])]
    first = cfg.get("first_year") or 0
    kept, seen_doi, seen_title = [], set(), set()
    # Prefer records with a DOI and the earliest date (version of record before reprints).
    for w in sorted(works, key=lambda w: (not w.get("doi"), w.get("publication_date") or "")):
        doi, t = doi_of(w), norm_title(w.get("title"))
        src = (w.get("primary_location") or {}).get("source") or {}
        if (not t or not src.get("display_name") or w["type"] not in types or src.get("type") in bad_src
                or doi in excl or w["publication_year"] < first
                or any(b in (w["title"] or "").lower() for b in bad_words)
                or (doi and doi in seen_doi) or t in seen_title):
            continue
        seen_doi.add(doi)
        seen_title.add(t)
        kept.append(w)
    return kept


def author_name(a, by_orcid, fixes):
    """Group members by their configured name (OpenAlex sometimes swaps first
    and last name on duplicate author records); others via `name_fixes`."""
    orcid = (a["author"].get("orcid") or "").rsplit("/", 1)[-1]
    name = by_orcid.get(orcid) or a["author"]["display_name"]
    return fixes.get(name, name)


def render(works, cfg):
    by_orcid = {p["orcid"]: p["name"] for p in cfg["people"]}
    fixes = cfg.get("name_fixes", {})
    by_year = defaultdict(list)
    for w in works:
        by_year[w["publication_year"]].append(w)
    years = sorted(by_year, reverse=True)
    out = []
    for y in years:
        out.append(f'<h2 id="y{y}">{y}</h2>')
        for w in sorted(by_year[y], key=lambda w: w.get("publication_date") or "", reverse=True):
            doi = doi_of(w)
            url = f"https://doi.org/{doi}" if doi else w["id"]
            authors = ", ".join(html.escape(short_name(author_name(a, by_orcid, fixes)))
                                for a in w["authorships"])
            journal, vol, pages = citation(w)
            ref = f"{html.escape(journal)}, <b>{y}</b>"
            if vol:
                ref += f", {html.escape(vol)}"
            if pages:
                ref += f", {html.escape(pages)}"
            img = toc_image(doi)
            img_html = f'<img src="{img}" alt="" loading="lazy">' if img else ""
            out.append(
                f'<div class="pub">{img_html}<div>'
                f'<a class="t" href="{url}" target="_blank" rel="noopener">{html.escape(w["title"] or "")}</a>'
                f'<div class="a">{authors}</div><div class="j">{ref}</div></div></div>')
    nav = " ".join(f'<a href="#y{y}">{y}</a>' for y in years)
    return f"""<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{html.escape(cfg['title'])}</title>
<style>
body{{font-family:Roboto,Helvetica,Arial,sans-serif;color:#212121;margin:0 auto;max-width:960px;padding:0 16px 8px;line-height:1.4}}
nav{{position:sticky;top:0;background:#fff;padding:8px 0;border-bottom:1px solid #ddd;font-size:14px;z-index:1}}
nav a{{color:#1565c0;text-decoration:none;margin-right:8px;white-space:nowrap}}
h2{{border-bottom:2px solid #333;padding-bottom:4px;margin-top:28px;font-weight:500}}
.pub{{display:flex;gap:18px;margin:14px 0}}
.pub img{{width:220px;flex:none;object-fit:contain}}
.t{{font-weight:700;color:#212121;text-decoration:none}}
.t:hover{{color:#1565c0;text-decoration:underline}}
.a{{font-style:italic;color:#444;font-size:14px}}
.j{{font-size:14px}}
footer{{color:#888;font-size:12px;margin:30px 0 10px}}
@media(max-width:600px){{.pub{{flex-direction:column}}.pub img{{width:100%}}}}
</style></head><body>
<nav>{nav}</nav>
{chr(10).join(out)}
<footer>{len(works)} publications · updated {time.strftime("%Y-%m-%d")}</footer>
</body></html>
"""


def main():
    report = "--report" in sys.argv
    cfg = json.loads(CONFIG.read_text())
    works = keep(collect(cfg, report), cfg)
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(render(works, cfg), encoding="utf-8")
    print(f"{len(works)} publications -> {OUT}", file=sys.stderr)


if __name__ == "__main__":
    main()
