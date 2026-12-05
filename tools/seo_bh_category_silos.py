#!/usr/bin/env python3
"""Assign every Bahrain post to its city, service category, group, and group×city."""
from __future__ import annotations

import json
import os
import re
import sys
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor, as_completed

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from rewrite_bh_articles import CITIES, parse_title  # noqa: E402
from rewrite_bh_kayan import CITY_SLUG, cli, req  # noqa: E402

PARENTS = {
    "cleaning": {
        "name": "خدمات التنظيف",
        "slug": "cleaning",
        "existing": 20,
        "geo": "خدمات التنظيف",
        "desc": "خدمات التنظيف والتعقيم في البحرين: منازل وشقق وفلل وخزانات وواجهات بعد معاينة الموقع.",
    },
    "pest": {
        "name": "مكافحة الحشرات",
        "slug": "pest-control",
        "existing": 22,
        "geo": "مكافحة الحشرات",
        "desc": "مكافحة الحشرات والقوارض والطيور في البحرين بمواد تُوضَّح قبل التنفيذ وبعد المعاينة.",
    },
    "leak": {
        "name": "كشف تسربات المياه",
        "slug": "water-leak-detection",
        "existing": 10,
        "geo": "كشف التسربات",
        "desc": "كشف تسربات المياه والغاز والتكييف في البحرين بدون تكسير عشوائي، مع تقرير قبل الإصلاح.",
    },
    "insulation": {
        "name": "خدمات العزل",
        "slug": "roof-insulation",
        "existing": 12,
        "geo": "خدمات العزل",
        "desc": "عزل الأسطح والخزانات والحمامات والعزل الحراري والمائي والصوتي في البحرين بعد فحص المصدر.",
    },
    "plumbing": {
        "name": "خدمات السباكة",
        "slug": "plumbing",
        "existing": 16,
        "geo": "خدمات السباكة",
        "desc": "السباكة وتسليك المجاري والسخانات والمضخات في البحرين حسب حالة التمديدات لا سعر جاهز.",
    },
    "ac": {
        "name": "التكييف والكهرباء",
        "slug": "ac-electrical",
        "existing": 18,
        "geo": "التكييف والكهرباء",
        "desc": "تكييف وكهرباء وإنارة ولوحات في البحرين: تركيب وصيانة وكشف أعطال بعد المعاينة.",
    },
    "gardens": {
        "name": "الحدائق والمسابح",
        "slug": "gardens-pools",
        "existing": 24,
        "geo": "الحدائق والمسابح",
        "desc": "تنسيق الحدائق والعشب والري والمسابح الخارجية في البحرين حسب مساحة الموقع.",
    },
    "painting": {
        "name": "الصبغ والديكورات",
        "slug": "painting-decor",
        "existing": 26,
        "geo": "الصبغ والديكورات",
        "desc": "صبغ وديكورات وجبس بورد وورق جدران في البحرين بعد تحضير السطح واختيار الخامة.",
    },
    "maintenance": {
        "name": "الصيانة العامة",
        "slug": "general-maintenance",
        "existing": 14,
        "geo": "الصيانة العامة",
        "desc": "صيانة المباني والترميم والفحص والعقود العامة في البحرين بنطاق مكتوب بعد المعاينة.",
    },
    "shipping": {
        "name": "خدمات الشحن",
        "slug": "shipping",
        "existing": 0,
        "geo": "خدمات الشحن",
        "desc": "شحن داخلي ودولي وطرود وبضائع وأثاث وسيارات من البحرين حسب وزن الشحنة وأوراقها.",
    },
    "moving": {
        "name": "نقل الأثاث",
        "slug": "moving",
        "existing": 0,
        "geo": "نقل الأثاث",
        "desc": "نقل العفش والتغليف والتخزين داخل البحرين مع جرد وصور قبل التحميل.",
    },
    "solar": {
        "name": "الطاقة الشمسية",
        "slug": "solar-energy",
        "existing": 0,
        "geo": "الطاقة الشمسية",
        "desc": "أنظمة طاقة شمسية وسخانات وأجهزة تكييف شمسية في البحرين حسب استهلاك الموقع.",
    },
    "appliances": {
        "name": "صيانة الأجهزة",
        "slug": "appliance-repair",
        "existing": 0,
        "geo": "صيانة الأجهزة",
        "desc": "صيانة الثلاجات والغسالات والأفران والأجهزة المنزلية في البحرين بعد تشخيص العطل.",
    },
    "building": {
        "name": "التشطيبات والبناء",
        "slug": "building-finishing",
        "existing": 0,
        "geo": "التشطيبات والبناء",
        "desc": "تشطيبات الأرضيات والأبواب والمطابخ والملاحق في البحرين حسب مخطط الموقع.",
    },
    "home_tech": {
        "name": "الأنظمة المنزلية",
        "slug": "home-systems",
        "existing": 0,
        "geo": "الأنظمة المنزلية",
        "desc": "كاميرات ودش وأنظمة صوت وتركيبات تقنية منزلية في البحرين بعد تحديد النقاط.",
    },
    "carpentry": {
        "name": "النجارة والحدادة",
        "slug": "carpentry-metal",
        "existing": 0,
        "geo": "النجارة والحدادة",
        "desc": "نجارة أثاث وحدادة أبواب ونوافذ في البحرين حسب القياس والخشب أو المعدن.",
    },
}

CITY_DESC = {
    "المنامة": "المنامة عاصمة البحرين: صفحات خدمات ركن التطور في السيف والجفير والعدلية والأحياء المجاورة.",
    "المحرق": "المحرق: صفحات الخدمات في الحد والبسرة والمحرق الجديدة والبيوت المتلاصقة قرب المطار.",
    "الرفاع": "الرفاع الشرقي والغربي: صفحات الخدمات للفلل والأسطح والحدائق المتباعدة.",
    "مدينة حمد": "مدينة حمد: صفحات الخدمات للبيوت المرقّمة والأحياء السكنية الهادئة.",
    "مدينة عيسى": "مدينة عيسى: صفحات الخدمات بين المنامة والرفاع قرب المدارس والسوق.",
    "عالي": "عالي البلد والجديدة: صفحات الخدمات للفلل والحدائق الداخلية.",
    "سترة": "سترة: صفحات الخدمات قرب البلد والمنطقة الصناعية مع مراعاة حركة الشاحنات.",
    "البديع": "البديع وباربار: صفحات الخدمات للفلل الساحلية والمدخل الداخلي بعد الطريق.",
}

# First match wins. More specific tokens before broad ones.
RULES: list[tuple[str, tuple[str, ...]]] = [
    ("shipping", ("freight", "shipping")),
    ("moving", ("-moving", "piano-moving", "furniture-packaging", "furniture-assembly", "furniture-storage")),
    ("solar", ("solar-",)),
    ("pest", ("-control", "pigeon-", "bird-sound", "bird-control")),
    ("leak", ("leak-detection", "water-pipe-leak")),
    ("insulation", ("insulation", "waterproofing", "soundproofing", "humidity-treatment", "tank-lining")),
    ("carpentry", ("carpenter", "blacksmith")),
    ("home_tech", ("cctv-tech", "satellite-tech", "sat-dish", "home-audio", "ac-tech")),
    ("appliances", (
        "fridge-", "washer-", "dryer-", "microwave-", "oven-", "stove-", "vacuum-",
        "appliance-", "water-cooler", "water-heater-maintenance", "kitchen-hoods",
        "air-purification", "tank-water-chiller", "water-filters", "ro-plants",
    )),
    ("cleaning", (
        "stone-facade-cleaning", "glass-facade-cleaning", "facade-cleaning",
    )),
    ("gardens", (
        "landscaping", "garden-", "irrigation", "pergola", "palm-tree", "natural-grass",
        "artificial-grass", "wall-grass", "wall-fountain", "artificial-waterfall",
        "stone-pathway", "wooden-arbor", "garden-seating", "shades-sails", "pool-maintenance",
    )),
    ("painting", (
        "paint", "painting", "wallpaper", "gypsum", "decor-design", "false-ceiling",
        "suspended-ceiling", "painter", "decorative-wall", "electric-spray",
        "post-leak-repaint", "wood-doors-windows-painting",
    )),
    ("building", (
        "ceramic", "parquet", "vinyl", "marble-granite", "stone", "plastering", "brickwork",
        "kerbstone", "interlock", "doors-installation", "windows-installation",
        "kitchen-installation", "glass-alum", "floor-carpeting", "wall-foam",
        "annex-building", "majlis-building", "outdoor-", "block-fences", "crack-repair",
        "renovation", "villa-inspection", "bathroom-renovation", "kitchen-renovation",
    )),
    ("plumbing", (
        "plumber", "plumbing", "drain-unclogging", "septic-tank", "water-heater-installation",
        "water-pump", "sanitary", "drainage-pipe", "central-heater",
        "new-building-electrical-plumbing",
    )),
    ("ac", (
        "electrician", "electrical-", "ac-", "split-ac", "central-ac", "window-ac",
        "cooling-", "commercial-refrigeration", "indoor-outdoor-lighting", "electric-panel",
        "new-electrical", "24h-emergency",
    )),
    ("cleaning", (
        "cleaning", "disinfection", "marble-polishing", "moquette", "carpet-", "sofa-",
        "curtain-", "mattress-", "deep-cleaning", "duct-cleaning", "chimney-cleaning",
    )),
    ("maintenance", (
        "maintenance", "elevator", "cctv-maintenance", "automatic-doors", "building-maintenance",
        "general-maintenance",
    )),
]

SPECIFIC_NAME = {
    "home-plumber-elec": "سباكة منزلية متكاملة",
    "home-electrician-elec": "كهرباء منزلية متكاملة",
}

PARENT_SLUGS = {spec["slug"] for spec in PARENTS.values()}


def family_of(slug: str) -> str:
    for sl in sorted(CITY_SLUG.values(), key=len, reverse=True):
        if slug.endswith("-" + sl):
            return slug[: -(len(sl) + 1)]
    return slug


def city_from_slug(slug: str) -> str:
    for name, sl in CITY_SLUG.items():
        if slug.endswith("-" + sl):
            return name
    return ""


def parent_key(fam: str) -> str:
    for key, tokens in RULES:
        if any(tok in fam for tok in tokens):
            return key
    return "maintenance"


def specific_slug(fam: str, parent_slug: str) -> str:
    if fam == parent_slug or fam in PARENT_SLUGS:
        return f"{fam}-service"
    return fam


def q(text: str) -> str:
    return (text or "").replace("'", "’").replace("\n", " ").strip()


def rest(method: str, route: str, payload=None, timeout: int = 120):
    return req(method, route, payload, timeout=timeout)


def fetch_posts() -> list[dict]:
    posts = []
    page = 1
    while page <= 40:
        code, data = rest(
            "GET",
            f"/wp/v2/posts&per_page=100&page={page}&context=edit&status=publish"
            "&_fields=id,slug,title,categories,cities",
        )
        if code != 200 or not data:
            break
        posts.extend(data)
        print(f"fetched page {page} n={len(data)} total={len(posts)}", flush=True)
        if len(data) < 100:
            break
        page += 1
        time.sleep(0.05)
    return posts


def fetch_categories() -> dict[str, dict]:
    out: dict[str, dict] = {}
    page = 1
    while page <= 20:
        code, data = rest("GET", f"/wp/v2/categories&per_page=100&page={page}&_fields=id,name,slug,parent,description")
        if code != 200 or not data:
            break
        for t in data:
            out[t["slug"]] = t
        if len(data) < 100:
            break
        page += 1
    return out


def ensure_category(name: str, slug: str, desc: str, parent: int, cache: dict, *, force: bool = False) -> int:
    slug = slug.strip().lower()
    cur = cache.get(slug)
    payload = {"name": name, "slug": slug, "description": q(desc), "parent": int(parent or 0)}
    if cur:
        # Never turn a top-level group into a leaf by matching its slug.
        if int(parent or 0) and int(cur.get("parent") or 0) == 0:
            raise RuntimeError(f"refusing to overwrite parent category {slug}")
        need = force or (
            cur.get("name") != name
            or (cur.get("parent") or 0) != payload["parent"]
            or not (cur.get("description") or "").strip()
        )
        if need and (
            cur.get("name") != name
            or (cur.get("parent") or 0) != payload["parent"]
            or (cur.get("description") or "") != payload["description"]
        ):
            code, data = rest("POST", f"/wp/v2/categories/{cur['id']}", payload)
            if code not in (200, 201):
                print("update fail", slug, code, str(data)[:160], flush=True)
                return int(cur["id"])
            cache[slug] = {
                "id": data["id"],
                "name": data["name"],
                "slug": data["slug"],
                "parent": data.get("parent") or 0,
                "description": data.get("description") or "",
            }
        return int(cache[slug]["id"])
    code, data = rest("POST", "/wp/v2/categories", payload)
    if code in (200, 201) and data.get("id"):
        cache[slug] = {
            "id": data["id"],
            "name": data["name"],
            "slug": data["slug"],
            "parent": data.get("parent") or 0,
            "description": data.get("description") or "",
        }
        print("created", slug, data["id"], flush=True)
        return int(data["id"])
    if isinstance(data, dict) and (data.get("data") or {}).get("term_id"):
        tid = int(data["data"]["term_id"])
        cache[slug] = {"id": tid, "name": name, "slug": slug, "parent": parent, "description": desc}
        rest("POST", f"/wp/v2/categories/{tid}", payload)
        return tid
    print("create fail", slug, code, str(data)[:180], flush=True)
    raise RuntimeError(f"category {slug}")


def specific_desc(svc: str, fam: str) -> str:
    return (
        f"تصنيف {svc} في مملكة البحرين: صفحات المدن الثماني لركن التطور لهذه الخدمة بعد المعاينة، "
        f"وليست قائمة أسعار جاهزة أو تقييمات مخترعة."
    )


def geo_desc(geo: str, city: str) -> str:
    return (
        f"{geo} في {city}: مقالات ركن التطور المرتبطة بهذه المجموعة داخل {city} "
        f"حتى يرتبط البحث بالمدينة والخدمة معاً."
    )


def classify(posts: list[dict]) -> tuple[list[dict], list[tuple[str, str]]]:
    recs = []
    unknown = []
    maint_tokens = RULES[-1][1]
    for p in posts:
        title = (p.get("title") or {}).get("raw") or (p.get("title") or {}).get("rendered") or ""
        title = re.sub(r"<[^>]+>", "", title).strip()
        slug = p.get("slug") or ""
        svc, city = parse_title(title)
        fam = family_of(slug)
        svc = SPECIFIC_NAME.get(fam, svc)
        slug_city = city_from_slug(slug)
        city = city or slug_city
        key = parent_key(fam)
        if key == "maintenance" and not any(tok in fam for tok in maint_tokens) and fam not in (
            "general-maintenance",
            "building-maintenance",
            "elevator-maintenance",
            "cctv-maintenance",
            "automatic-doors-maintenance",
        ):
            unknown.append((fam, svc))
        recs.append(
            {
                "id": p["id"],
                "slug": slug,
                "title": title,
                "svc": svc or fam,
                "city": city,
                "fam": fam,
                "parent": key,
                "cur_cats": [int(x) for x in (p.get("categories") or [])],
                "cur_cities": [int(x) for x in (p.get("cities") or [])],
            }
        )
    return recs, unknown


def assign_one(rec: dict, cat_ids: list[int], city_id: int) -> str:
    wanted_cats = sorted(int(x) for x in cat_ids)
    wanted_city = [int(city_id)]
    if sorted(rec["cur_cats"]) == wanted_cats and rec["cur_cities"] == wanted_city:
        return f"{rec['id']} skip"
    payload = {"categories": cat_ids, "cities": wanted_city}
    last = ""
    for attempt in range(4):
        try:
            code, out = rest("POST", f"/wp/v2/posts/{rec['id']}", payload, timeout=120)
        except Exception as exc:  # noqa: BLE001
            last = f"{rec['id']} exc:{exc}"
            time.sleep(8 * (attempt + 1))
            continue
        if code in (200, 201):
            rec["cur_cats"] = wanted_cats
            rec["cur_cities"] = wanted_city
            return f"{rec['id']} ok"
        last = f"{rec['id']} err{code}:{str(out)[:70]}"
        if code in (429, 503, 508, 500):
            time.sleep(12 * (attempt + 1))
            continue
        if attempt == 1:
            code2, out2 = rest("POST", f"/wp/v2/posts/{rec['id']}", {"categories": cat_ids}, timeout=120)
            slc = CITY_SLUG.get(rec["city"])
            if slc:
                cli(f"post term set {rec['id']} cities {slc}", write=True)
            if code2 in (200, 201):
                rec["cur_cats"] = wanted_cats
                return f"{rec['id']} ok"
            last = f"{rec['id']} err{code2}:{str(out2)[:70]}"
        time.sleep(4 * (attempt + 1))
    return last or f"{rec['id']} err"


def main() -> int:
    dry = "--dry-run" in sys.argv
    workers = 1
    if "--workers=2" in sys.argv:
        workers = 2
    posts = fetch_posts()
    recs, unknown = classify(posts)
    by_parent = Counter(r["parent"] for r in recs)
    print("posts", len(recs), "parents", dict(by_parent), flush=True)
    print("fallback_maintenance_extra", len(unknown), flush=True)
    for fam, svc in sorted(set(unknown))[:40]:
        print("  FALLBACK", fam, svc, flush=True)

    if dry:
        for r in recs:
            if r["slug"] == "apartment-cleaning-manama":
                print("SAMPLE", r)
        need = [r for r in recs if len(r["cur_cats"]) < 3]
        print("need_assign", len(need), flush=True)
        return 0

    cache = fetch_categories()
    parent_ids: dict[str, int] = {}
    for key, spec in PARENTS.items():
        pid = ensure_category(spec["name"], spec["slug"], spec["desc"], 0, cache, force=True)
        parent_ids[key] = pid
        print("parent", key, pid, flush=True)

    from rewrite_bh_kayan import CITY_IDS, load_city_ids

    load_city_ids()
    for name, desc in CITY_DESC.items():
        cid = CITY_IDS.get(name)
        if not cid:
            continue
        rest("POST", f"/wp/v2/cities/{cid}", {"description": desc})
        print("city desc", name, cid, flush=True)

    fam_svc = {}
    for r in recs:
        fam_svc.setdefault(r["fam"], r["svc"])

    specific_ids: dict[str, int] = {}
    for fam, svc in sorted(fam_svc.items()):
        key = parent_key(fam)
        pid = parent_ids[key]
        sslug = specific_slug(fam, PARENTS[key]["slug"])
        sid = ensure_category(svc, sslug, specific_desc(svc, fam), pid, cache)
        specific_ids[fam] = sid

    geo_ids: dict[tuple[str, str], int] = {}
    for key, spec in PARENTS.items():
        pid = parent_ids[key]
        for city, cslug in CITY_SLUG.items():
            gslug = f"{spec['slug']}-{cslug}"
            gname = f"{spec['geo']} في {city}"
            gid = ensure_category(gname, gslug, geo_desc(spec["geo"], city), pid, cache)
            geo_ids[(key, city)] = gid

    jobs = []
    skip_now = 0
    for r in recs:
        cats = [
            specific_ids[r["fam"]],
            parent_ids[r["parent"]],
            geo_ids[(r["parent"], r["city"])],
        ]
        city_id = CITY_IDS[r["city"]]
        if sorted(r["cur_cats"]) == sorted(cats) and r["cur_cities"] == [city_id]:
            skip_now += 1
            continue
        jobs.append((r, cats, city_id))
    print(f"jobs {len(jobs)} already_ok {skip_now}", flush=True)

    ok = skip = err = 0
    if workers <= 1:
        for i, (r, cats, cid) in enumerate(jobs, 1):
            try:
                msg = assign_one(r, cats, cid)
            except Exception as exc:  # noqa: BLE001
                msg = f"{r['id']} exc:{exc}"
            if msg.endswith(" ok"):
                ok += 1
            elif msg.endswith(" skip"):
                skip += 1
            else:
                err += 1
                print(msg, flush=True)
            if i % 25 == 0 or i == len(jobs):
                print(f"progress {i}/{len(jobs)} ok={ok} skip={skip} err={err}", flush=True)
            time.sleep(0.18)
    else:
        with ThreadPoolExecutor(max_workers=workers) as pool:
            futs = {pool.submit(assign_one, r, cats, cid): r for r, cats, cid in jobs}
            done_n = 0
            for fut in as_completed(futs):
                rec = futs[fut]
                try:
                    msg = fut.result()
                except Exception as exc:  # noqa: BLE001
                    msg = f"{rec['id']} exc:{exc}"
                if msg.endswith(" ok"):
                    ok += 1
                elif msg.endswith(" skip"):
                    skip += 1
                else:
                    err += 1
                    print(msg, flush=True)
                done_n += 1
                if done_n % 25 == 0:
                    print(f"progress ok={ok} skip={skip} err={err}", flush=True)
                time.sleep(0.08)
    print(f"assign ok={ok} skip={skip + skip_now} err={err}", flush=True)

    for slug in (
        "apartment-cleaning-manama",
        "home-cleaning-muharraq",
        "air-freight-sitra",
        "carpenter-aali",
        "water-leak-detection-riffa",
    ):
        code, data = rest("GET", f"/wp/v2/posts&slug={slug}&_fields=id,slug,title,categories,cities")
        print("VERIFY", slug, json.dumps(data, ensure_ascii=False)[:400], flush=True)

    cli(
        "cache purge --url=https://www.rukn-eltatawer.com/bh/,"
        "https://www.rukn-eltatawer.com/bh/category/apartment-cleaning/,"
        "https://www.rukn-eltatawer.com/bh/category/cleaning-manama/,"
        "https://www.rukn-eltatawer.com/bh/city/manama/",
        write=True,
    )
    print("done", flush=True)
    return 0 if err == 0 else 1


if __name__ == "__main__":
    raise SystemExit(main())
