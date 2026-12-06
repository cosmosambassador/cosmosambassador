#!/usr/bin/env python3
"""Generate REPO-INDEX.md: every repo the owner has, grouped by archive lane.

Stdlib only. Lane rules live in .github/repo-lanes.json (edit that, not this).

Data source, in order:
  --input FILE        a JSON list of repo objects in GitHub REST API shape (offline / seeding)
  REPO_INDEX_TOKEN    token that can read private repos -> GET /user/repos?affiliation=owner
  GITHUB_TOKEN        (workflow default) public repos only -> GET /users/{owner}/repos

Full runs refresh .github/repo-index-cache.json. Public-only runs reuse the cached
private repos (marked "cached") so a run without the secret never drops them.
The file is only rewritten when something other than the generated-at line changed.
"""
import argparse
import datetime as dt
import json
import os
import re
import sys
import urllib.error
import urllib.request

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
LANES = os.path.join(ROOT, ".github", "repo-lanes.json")
CACHE = os.path.join(ROOT, ".github", "repo-index-cache.json")
OUT = os.path.join(ROOT, "REPO-INDEX.md")
GEN_PREFIX = "**Generated at:**"


def api(url, token):
    req = urllib.request.Request(url, headers={
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
        "User-Agent": "repo-index-builder",
        **({"Authorization": "Bearer " + token} if token else {}),
    })
    with urllib.request.urlopen(req, timeout=60) as r:
        return json.load(r)


def fetch_all(url, token):
    out, page = [], 1
    while True:
        sep = "&" if "?" in url else "?"
        batch = api(f"{url}{sep}per_page=100&page={page}", token)
        out.extend(batch)
        if len(batch) < 100:
            return out
        page += 1


def later_date(r):
    vals = [v for v in (r.get("pushed_at"), r.get("updated_at")) if v]
    return max(vals)[:10] if vals else ""


def one_line(desc, limit=140):
    s = re.sub(r"\s+", " ", (desc or "")).strip()
    s = re.sub(r"^[#>*\-\s]+", "", s).replace("|", "\\|")
    if not s:
        return "no description"
    if len(s) > limit:
        s = s[:limit].rsplit(" ", 1)[0].rstrip(",;:-–—") + "…"
    return s


def slim(r):
    return {
        "name": r["name"],
        "private": bool(r.get("private")),
        "url": r.get("html_url") or f"https://github.com/{r.get('full_name', r['name'])}",
        "date": later_date(r) or r.get("date", ""),
        "language": r.get("language"),
        "description": (r.get("description") or "")[:400],
        "topics": r.get("topics") or [],
        "archived": bool(r.get("archived")),
        "fork": bool(r.get("fork")),
    }


def lane_for(row, cfg):
    ov = cfg.get("overrides", {})
    if row["name"] in ov and not row["name"].startswith("_"):
        return ov[row["name"]]
    for lane in cfg["lanes"]:
        for rx in lane.get("name_regex", []):
            if re.search(rx, row["name"], re.I):
                return lane["name"]
        for rx in lane.get("description_regex", []):
            if re.search(rx, row["description"], re.I):
                return lane["name"]
        for t in lane.get("topics", []):
            if t in row["topics"]:
                return lane["name"]
    return None


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", help="JSON list of repos in API shape; treated as a full (private-inclusive) run")
    ap.add_argument("--now", help="override generated date (YYYY-MM-DD), for testing")
    a = ap.parse_args()
    cfg = json.load(open(LANES))
    owner = cfg["owner"]
    warnings, mode, cached_names = [], "full", set()

    if a.input:
        repos = [slim(r) for r in json.load(open(a.input))]
    else:
        pat = os.environ.get("REPO_INDEX_TOKEN", "").strip()
        gh = os.environ.get("GITHUB_TOKEN", "").strip()
        repos = None
        if pat:
            try:
                me = api("https://api.github.com/user", pat)["login"]
                if me.lower() == owner.lower():
                    repos = [slim(r) for r in fetch_all("https://api.github.com/user/repos?affiliation=owner", pat)]
                else:
                    warnings.append(f"REPO_INDEX_TOKEN belongs to {me}, not {owner}; ignored.")
            except urllib.error.HTTPError as e:
                warnings.append(f"REPO_INDEX_TOKEN was rejected (HTTP {e.code}); ignored.")
        if repos is None:
            mode = "public-only"
            tok = gh or pat
            repos = [slim(r) for r in fetch_all(f"https://api.github.com/users/{owner}/repos", tok)
                     if not r.get("private")]
            live = {r["name"] for r in repos}
            if os.path.exists(CACHE):
                for r in json.load(open(CACHE))["repos"]:
                    if r["private"] and r["name"] not in live:
                        r["cached"] = True
                        repos.append(r)
                        cached_names.add(r["name"])
            warnings.append(
                "This run could not read private repositories (no valid `REPO_INDEX_TOKEN` secret). "
                f"Public repos are live; {len(cached_names)} private repos are shown from the last full run "
                "and are marked *(cached)*."
            )

    if mode == "full":
        json.dump({"owner": owner, "repos": sorted(repos, key=lambda r: r["name"].lower())},
                  open(CACHE, "w"), indent=1, ensure_ascii=False)
        open(CACHE, "a").write("\n")

    ps = cfg.get("private_repos", {})
    if not ps.get("show", True):
        repos = [r for r in repos if not r["private"]]

    today = dt.date.fromisoformat(a.now) if a.now else dt.datetime.now(dt.timezone.utc).date()
    stale_days = int(cfg.get("stale_days", 60))
    lane_names = [l["name"] for l in cfg["lanes"]]
    groups = {n: [] for n in lane_names}
    unsorted = []
    for r in repos:
        r["stale"] = bool(r["date"]) and (today - dt.date.fromisoformat(r["date"])).days >= stale_days
        lane = lane_for(r, cfg)
        (groups[lane] if lane in groups else unsorted).append(r)
    ulabel = cfg.get("unsorted_label", "Unsorted / needs a lane")

    def row(r):
        desc = one_line(r["description"])
        if r["private"] and not ps.get("show_description", True):
            desc = "private repository"
        vis = "private" if r["private"] else "public"
        if r.get("cached"):
            vis += " *(cached)*"
        flags = []
        if r["stale"]:
            flags.append("⚠️ stale")
        if r["archived"]:
            flags.append("archived")
        return (f"| [{r['name']}]({r['url']}) | {vis} | {r['date'] or '—'} | "
                f"{r['language'] or '—'} | {desc} | {' · '.join(flags)} |")

    def table(rs):
        rs = sorted(rs, key=lambda r: (r["date"] == "", ), reverse=False)
        rs = sorted(rs, key=lambda r: r["name"].lower())
        rs = sorted(rs, key=lambda r: r["date"], reverse=True)
        return ["| Repo | Visibility | Updated | Language | Purpose | Status |",
                "|---|---|---|---|---|---|"] + [row(r) for r in rs]

    total = len(repos)
    stale_total = sum(r["stale"] for r in repos)
    priv = sum(r["private"] for r in repos)
    L = ["# Repository Index — cosmosambassador", "",
         f"{GEN_PREFIX} {dt.datetime.now(dt.timezone.utc).strftime('%Y-%m-%d %H:%M UTC')} "
         "(refreshed only when the content below changes; stale flags are recalculated daily)", "",
         f"**Total repositories:** {total} ({total - priv} public, {priv} private) · "
         f"**Stale (not updated in {stale_days}+ days):** {stale_total}", ""]
    for w in warnings:
        L += [f"> ⚠️ {w}", ""]
    L += ["| Lane | Repos | Stale |", "|---|---|---|"]
    for n in lane_names:
        L.append(f"| [{n}](#{re.sub(r'[^a-z0-9 -]', '', n.lower()).replace(' ', '-')}) | {len(groups[n])} | "
                 f"{sum(r['stale'] for r in groups[n])} |")
    L.append(f"| [{ulabel}](#{re.sub(r'[^a-z0-9 -]', '', ulabel.lower()).replace(' ', '-')}) | {len(unsorted)} | "
             f"{sum(r['stale'] for r in unsorted)} |")
    L += ["", "Updated date is the later of `pushed_at` and `updated_at` (UTC). Purpose is the first line of the repo's "
          "GitHub description, shortened; empty descriptions show *no description*. Lane rules: "
          "[`.github/repo-lanes.json`](.github/repo-lanes.json). Generated by "
          "[`scripts/build-repo-index.py`](scripts/build-repo-index.py) via "
          "[`repo-index.yml`](.github/workflows/repo-index.yml). Also see the [AI Symbiote Roster](./SYMBIOTE-ROSTER.md).", ""]
    blurbs = {l["name"]: l.get("blurb", "") for l in cfg["lanes"]}
    for n in lane_names:
        L += [f"## {n}", ""]
        if blurbs[n]:
            L += [f"*{blurbs[n]}*", ""]
        L += table(groups[n]) if groups[n] else ["_No repositories assigned to this lane yet._"]
        L.append("")
    L += [f"## {ulabel}", "",
          "*Repos that don't clearly fit a lane. Add them to `overrides` in `.github/repo-lanes.json` to place them.*", ""]
    L += table(unsorted) if unsorted else ["_None._"]
    L.append("")
    new = "\n".join(L)

    def strip_gen(t):
        return "\n".join(l for l in t.splitlines() if not l.startswith(GEN_PREFIX))

    old = open(OUT).read() if os.path.exists(OUT) else ""
    if strip_gen(old) == strip_gen(new):
        print("REPO-INDEX.md unchanged")
    else:
        open(OUT, "w").write(new)
        print(f"REPO-INDEX.md written: {total} repos, {stale_total} stale, mode={mode}")
    print(json.dumps({"total": total, "stale": stale_total, "mode": mode,
                      "lanes": {n: len(groups[n]) for n in lane_names}, "unsorted": [r["name"] for r in unsorted]}))


if __name__ == "__main__":
    sys.exit(main())
