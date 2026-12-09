#!/usr/bin/env python3
"""Surface category silos on each Bahrain article: crumbs, JSON-LD, primary category."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rewrite_bh_kayan import CITY_SLUG, cli, req, set_meta  # noqa: E402

MARKER = "kayan-seo-crumbs"
HOST = "https://www.rukn-eltatawer.com/bh"
PRIMARY = "#076bb5"
CITY_SLUGS = set(CITY_SLUG.values())


def rest(method: str, route: str, payload=None, timeout: int = 120):
    return req(method, route, payload, timeout=timeout)


def fetch_categories() -> dict[int, dict]:
    out: dict[int, dict] = {}
    page = 1
    while page <= 20:
        code, data = rest(
            "GET",
            f"/wp/v2/categories&per_page=100&page={page}&_fields=id,name,slug,parent,link",
        )
        if code != 200 or not data:
            break
        for t in data:
            out[int(t["id"])] = t
        if len(data) < 100:
            break
        page += 1
    return out


def fetch_cities() -> dict[int, dict]:
    out: dict[int, dict] = {}
    page = 1
    while page <= 5:
        code, data = rest(
            "GET",
            f"/wp/v2/cities&per_page=50&page={page}&_fields=id,name,slug,link",
        )
        if code != 200 or not data:
            break
        for t in data:
            out[int(t["id"])] = t
        if len(data) < 50:
            break
        page += 1
    return out


def fetch_posts() -> list[dict]:
    posts: list[dict] = []
    page = 1
    while page <= 40:
        code, data = rest(
            "GET",
            "/wp/v2/posts&per_page=50&page={page}&context=edit&status=publish"
            "&_fields=id,slug,title,content,categories,cities".format(page=page),
            timeout=120,
        )
        if code != 200 or not data:
            break
        posts.extend(data)
        print(f"fetched {page} n={len(data)} total={len(posts)}", flush=True)
        if len(data) < 50:
            break
        page += 1
        time.sleep(0.05)
    return posts


def split_cats(cat_ids: list[int], by_id: dict[int, dict]) -> tuple[dict | None, dict | None, dict | None]:
    group = leaf = geo = None
    for cid in cat_ids:
        c = by_id.get(int(cid))
        if not c:
            continue
        parent = int(c.get("parent") or 0)
        slug = (c.get("slug") or "").lower()
        if slug in ("uncategorized",):
            continue
        if parent == 0:
            group = c
        elif any(slug.endswith("-" + s) for s in CITY_SLUGS):
            geo = c
        else:
            leaf = c
    return leaf, group, geo


def crumbs_block(title: str, permalink: str, leaf, group, geo, city) -> str:
    items = [("الرئيسية", HOST + "/")]
    if group:
        items.append((group["name"], group.get("link") or f"{HOST}/category/{group['slug']}/"))
    if leaf:
        items.append((leaf["name"], leaf.get("link") or f"{HOST}/category/{leaf['slug']}/"))
    if geo:
        items.append((geo["name"], geo.get("link") or f"{HOST}/category/{geo['slug']}/"))
    if city:
        items.append((city["name"], city.get("link") or f"{HOST}/city/{city['slug']}/"))
    items.append((title, permalink))

    links = []
    for i, (name, url) in enumerate(items):
        if i == len(items) - 1:
            links.append(f'<span aria-current="page">{name}</span>')
        else:
            links.append(f'<a href="{url}">{name}</a>')
    sep = '<span class="sep" aria-hidden="true"> » </span>'
    inner = sep.join(links)
    nav = (
        f'<nav class="{MARKER}" aria-label="مسار التنقل" style="'
        "margin:0 0 18px;padding:10px 14px;border-radius:12px;background:#f5f9fd;"
        f"border-right:4px solid {PRIMARY};font-size:14px;line-height:1.8;overflow-x:auto;"
        '-webkit-overflow-scrolling:touch">'
        f"{inner}</nav>"
    )
    ld = {
        "@context": "https://schema.org",
        "@type": "BreadcrumbList",
        "itemListElement": [
            {"@type": "ListItem", "position": i + 1, "name": name, "item": url}
            for i, (name, url) in enumerate(items)
        ],
    }
    script = (
        '<script type="application/ld+json" class="' + MARKER + '-ld">'
        + json.dumps(ld, ensure_ascii=False, separators=(",", ":"))
        + "</script>"
    )
    return nav + script


def strip_old(html: str) -> str:
    html = re.sub(rf'<nav class="{MARKER}"[\s\S]*?</nav>', "", html, flags=re.I)
    html = re.sub(
        rf'<script type="application/ld\+json" class="{MARKER}-ld">[\s\S]*?</script>',
        "",
        html,
        flags=re.I,
    )
    return html


def process_one(post: dict, cats: dict[int, dict], cities: dict[int, dict]) -> str:
    pid = int(post["id"])
    slug = post.get("slug") or ""
    title = ((post.get("title") or {}).get("raw") or (post.get("title") or {}).get("rendered") or "").strip()
    title = re.sub(r"<[^>]+>", "", title)
    raw = ((post.get("content") or {}).get("raw")) or ""
    leaf, group, geo = split_cats(post.get("categories") or [], cats)
    city = None
    for cid in post.get("cities") or []:
        city = cities.get(int(cid))
        if city:
            break
    if not any((leaf, group, geo, city)):
        return f"{pid} skip-nocats"
    permalink = f"{HOST}/{slug}/"
    block = crumbs_block(title, permalink, leaf, group, geo, city)
    new_html = block + strip_old(raw).lstrip()
    payload = {"content": new_html}
    code, out = rest("POST", f"/wp/v2/posts/{pid}", payload, timeout=90)
    if code not in (200, 201):
        return f"{pid} post-{code}:{str(out)[:80]}"
    if leaf:
        set_meta(pid, "rank_math_primary_category", str(leaf["id"]))
    return f"{pid} ok"


def main() -> int:
    if not os.environ.get("WP_APP_PASSWORD"):
        print("WP_APP_PASSWORD missing", file=sys.stderr)
        return 1
    dry = "--dry-run" in sys.argv
    limit = None
    if "--limit" in sys.argv:
        limit = int(sys.argv[sys.argv.index("--limit") + 1])

    cli(
        "option patch update rank-math-options-general breadcrumbs_home_label الرئيسية",
        write=True,
    )

    cats = fetch_categories()
    cities = fetch_cities()
    posts = fetch_posts()
    if limit:
        posts = posts[:limit]
    print("cats", len(cats), "cities", len(cities), "posts", len(posts), flush=True)

    sample = next((p for p in posts if p.get("slug") == "home-cleaning-manama"), posts[0] if posts else None)
    if sample:
        leaf, group, geo = split_cats(sample.get("categories") or [], cats)
        print(
            "SAMPLE",
            sample.get("slug"),
            "leaf",
            (leaf or {}).get("name"),
            "group",
            (group or {}).get("name"),
            "geo",
            (geo or {}).get("name"),
            flush=True,
        )
        if dry:
            title = ((sample.get("title") or {}).get("raw") or "")
            print(crumbs_block(title, HOST + "/" + sample["slug"] + "/", leaf, group, geo, cities.get((sample.get("cities") or [0])[0])))
            return 0

    ok = skip = err = 0
    with ThreadPoolExecutor(max_workers=3) as pool:
        futs = {pool.submit(process_one, p, cats, cities): p for p in posts}
        done = 0
        for fut in as_completed(futs):
            try:
                msg = fut.result()
            except Exception as exc:  # noqa: BLE001
                msg = f"{futs[fut].get('id')} exc:{exc}"
            if msg.endswith(" ok"):
                ok += 1
            elif "skip" in msg:
                skip += 1
            else:
                err += 1
                if err <= 12:
                    print(msg, flush=True)
            done += 1
            if done % 50 == 0:
                print(f"progress {done}/{len(posts)} ok={ok} skip={skip} err={err}", flush=True)
            time.sleep(0.04)
    print(f"done ok={ok} skip={skip} err={err}", flush=True)
    cli(
        "cache purge --url=https://www.rukn-eltatawer.com/bh/home-cleaning-manama/,"
        "https://www.rukn-eltatawer.com/bh/category/home-cleaning/,"
        "https://www.rukn-eltatawer.com/bh/category/cleaning-manama/",
        write=True,
    )
    return 0 if err == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
