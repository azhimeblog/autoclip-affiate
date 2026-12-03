# Move the product stock to another computer as one .zip: product rows + info.json + pictures (shop videos optional).
# Nothing else from catalog.db goes in (no posts, pages, models or logins). Importing never opens Shopee.
# links="clear" leaves every affiliate link out: make_clip then builds new ones from the Shopee Affiliate account that
# is logged in on the other computer, so the commission goes to that account.
import json, os, re, shutil, tempfile, time, zipfile

import catalog, shopee

KEEP = ["id", "shop", "item", "url", "src_url", "affiliate", "title", "shop_name", "description", "rating", "reviews",
        "sold", "sold_text", "price_text", "commission", "commission_num", "commission_rate", "images", "videos",
        "n_images", "has_video", "added_at", "fetched_at"]
FILE = re.compile(r"(?:info\.json|product_lock\.txt|product\.jpg|img_\d\.jpg|shop_video\.mp4)")
NAME = re.compile(r"catalog/(\d+_\d+)/(" + FILE.pattern + ")")
MAX_FILE, MAX_TOTAL = 300 * 2**20, 20 * 2**30  # a broken or hostile zip must not fill the disk


def export(links="keep", video=False, used=False):
    """Write the zip to a temp file and return (open file, number of products)."""
    want = [catalog.S_OK] + ([catalog.S_CLIP, catalog.S_POST] if used else [])
    con = catalog.db()
    rows = [dict(r) for r in con.execute(f"SELECT {', '.join(KEEP)} FROM products WHERE status IN "
                                         f"({','.join('?' * len(want))}) ORDER BY added_at", want)]
    con.close()
    rows = [r for r in rows if os.path.exists(os.path.join(catalog.folder(r["id"]), "info.json"))]
    if not rows:
        raise ValueError("ไม่มีสินค้าที่ดึงข้อมูลแล้วให้ส่งออก")
    out = tempfile.TemporaryFile()
    with zipfile.ZipFile(out, "w", zipfile.ZIP_STORED) as z:
        for r in rows:
            if links == "clear":
                r["affiliate"], r["src_url"] = None, r["url"]  # src_url may be a personal s.shopee.co.th link too
            d = catalog.folder(r["id"])
            for f in sorted(os.listdir(d)):
                if FILE.fullmatch(f) and (video or f != "shop_video.mp4"):
                    z.write(os.path.join(d, f), f"catalog/{r['id']}/{f}")
            if not video:
                r["has_video"] = 0
        z.writestr("stock.json", json.dumps({"app": "SORADADAUTO", "version": 1, "links": links, "products": rows},
                                            ensure_ascii=False))
    out.seek(0)
    return out, len(rows)


def load(f):
    """Add the products of an exported zip. Products already here are left exactly as they are."""
    try:
        z = zipfile.ZipFile(f)
        data = json.loads(z.read("stock.json").decode("utf-8"))
        rows = data["products"]
        assert data.get("app") == "SORADADAUTO" and isinstance(rows, list)
    except Exception:
        raise ValueError("ไฟล์นี้ไม่ใช่ไฟล์สต็อกของ SORADADAUTO")
    files = {}
    for i in z.infolist():
        m = NAME.fullmatch(i.filename)  # only known file names inside catalog/<shop>_<item>/ are ever written
        if m and i.file_size <= MAX_FILE:
            files.setdefault(m[1], []).append((m[2], i))
    if sum(i.file_size for v in files.values() for _, i in v) > MAX_TOTAL:
        raise ValueError("ไฟล์ใหญ่เกินไป")
    con = catalog.db()
    added = known = bad = nolink = 0
    try:
        for r in rows:
            pid = str(r.get("id") or "") if isinstance(r, dict) else ""
            got = files.get(pid) or []
            if not re.fullmatch(r"\d+_\d+", pid) or "info.json" not in [n for n, _ in got]:
                bad += 1
                continue
            old = con.execute("SELECT status FROM products WHERE id=?", (pid,)).fetchone()
            if old and old["status"] not in (catalog.S_NEW, catalog.S_FAIL):
                known += 1
                continue
            d = catalog.folder(pid)
            os.makedirs(d, exist_ok=True)
            for name, i in got:
                with z.open(i) as src, open(os.path.join(d, name), "wb") as dst:
                    shutil.copyfileobj(src, dst)
            shop, item = pid.split("_")
            v = {k: r.get(k) for k in KEEP if isinstance(r.get(k), (str, int, float, type(None)))}
            v.update(id=pid, shop=shop, item=item, url=shopee.clean_url(shop, item), status=catalog.S_OK, error="",
                     added_at=time.time())
            if not re.match(r"https://(?:s\.)?shopee\.co\.th/", v.get("affiliate") or ""):
                v["affiliate"] = None
            if not re.match(r"https://(?:s\.)?shopee\.co\.th/", v.get("src_url") or ""):
                v["src_url"] = v["url"]
            if old:  # was waiting to be fetched here: keep this computer's own affiliate link if it has one
                mine = con.execute("SELECT affiliate FROM products WHERE id=?", (pid,)).fetchone()[0]
                v["affiliate"] = mine or v.get("affiliate")
                con.execute("DELETE FROM products WHERE id=?", (pid,))
            con.execute(f"INSERT INTO products ({', '.join(v)}) VALUES ({', '.join('?' * len(v))})", tuple(v.values()))
            added += 1
            nolink += not v.get("affiliate")
        con.commit()
    finally:
        con.close()
    return {"added": added, "known": known, "bad": bad, "nolink": nolink}
