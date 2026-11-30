# Per-clip results: Facebook reel numbers (Business Suite "Published" table) and Shopee Affiliate clicks/orders,
# matched to rows of the posts table and kept in catalog.db → post_stats. Shown on /clips.
import json, os, re, sqlite3, time

HERE = os.path.dirname(os.path.abspath(__file__))
DB = os.path.join(HERE, "catalog.db")
DEBUG = os.path.join(HERE, "jobs", "fbtest")
DATE = re.compile(r"^\d{1,2} [A-Z][a-z]+( \d{4})? \d{1,2}:\d{2}$")   # "30 November 12:00"
NUM = re.compile(r"^([-‑‒–—]{2}|[\d.,]+[KM]?)$")  # FB shows "no value" as ‑‑ (U+2011)


def db():
    c = sqlite3.connect(DB)
    c.row_factory = sqlite3.Row
    c.execute("""CREATE TABLE IF NOT EXISTS post_stats (post_id INTEGER PRIMARY KEY, views INTEGER, viewers INTEGER,
                 follows INTEGER, interactions INTEGER, clicks INTEGER, orders INTEGER, commission REAL,
                 fb_updated REAL, shopee_updated REAL)""")
    return c


def num(s):
    s = (s or "").replace(",", "").strip()
    if not s or not re.search(r"\d", s):
        return None
    mult = 1000 if s.endswith("K") else 1_000_000 if s.endswith("M") else 1
    try:
        return int(round(float(s.rstrip("KM")) * mult))
    except ValueError:
        return None


def _norm(t):
    return re.sub(r"\s+", "", (t or "").replace("…", "").replace("...", ""))


def parse_fb_row(cells):
    """['0:28', 'caption', 'Reel', 'page', 'Boost', 'Open Drop-down', '', '30 November 19:00',
        reach, views, viewers, follows, interactions, likes, comments, shares, saves, link clicks, …]"""
    di = next((i for i, c in enumerate(cells) if DATE.match(c)), None)
    if di is None:
        return None
    nums = [c for c in cells[di + 1:] if NUM.match(c)]
    if len(nums) < 5:
        return None
    caption = max(cells[:di], key=len)
    v = [num(x) for x in nums] + [None] * 10
    return {"caption": caption, "date": cells[di], "views": v[1], "viewers": v[2], "follows": v[3],
            "interactions": v[4], "comments": v[6], "shares": v[7]}


def save_fb(page_id, rows):
    os.makedirs(DEBUG, exist_ok=True)
    json.dump(rows, open(os.path.join(DEBUG, f"stats_raw_{page_id}.json"), "w", encoding="utf-8"),
              ensure_ascii=False, indent=1)
    c = db()
    posts = [dict(r) for r in c.execute(
        "SELECT id, caption FROM posts WHERE COALESCE(page_id,1)=? AND status='โพสต์แล้ว'", (page_id,))]
    matched = 0
    for cells in rows:
        r = parse_fb_row(cells)
        if not r:
            continue
        head = _norm(r["caption"])[:25]
        if len(head) < 8:
            continue
        hit = [p for p in posts if _norm(p["caption"]).startswith(head)]
        for p in hit:
            c.execute("""INSERT INTO post_stats (post_id, views, viewers, follows, interactions, fb_updated)
                         VALUES (?,?,?,?,?,?) ON CONFLICT(post_id) DO UPDATE SET views=excluded.views,
                         viewers=excluded.viewers, follows=excluded.follows, interactions=excluded.interactions,
                         fb_updated=excluded.fb_updated""",
                      (p["id"], r["views"], r["viewers"], r["follows"], r["interactions"], time.time()))
            matched += 1
    c.commit()
    return {"rows": len(rows), "matched": matched}


def for_post(post_id):
    c = db()
    r = c.execute("SELECT * FROM post_stats WHERE post_id=?", (post_id,)).fetchone()
    return dict(r) if r else None


def _baht(t):
    m = re.search(r"฿([\d,]+\.\d+)", t or "")
    return float(m.group(1).replace(",", "")) if m else 0.0


def _item(cell):
    lines = [x.strip() for x in (cell or "").split("\n") if x.strip()]
    iid = next((re.sub(r"\D", "", x) for x in lines if x.startswith("รหัสรายการสินค้า")), "")
    qty = next((int(x[1:]) for x in lines if re.fullmatch(r"x\d+", x)), 1)
    return {"name": lines[0] if lines else "", "item_id": iid, "qty": qty}


HEAD = re.compile(r"รหัสการสั่งซื้อ: (\S+)\s+สถานะการสั่งซื้อ:\s*(\S+)[\s\S]*?เวลาที่สั่งซื้อ: ([\d\- :]+?)\s*\n"
                  r"[\s\S]*?เวลาคลิก: ([\d\- :]+?)\s*\n")


def parse_orders(pages):
    """Order table rows (7 cells = new order, 4 cells = another item of the same order) + the order header
    blocks from the page text (code, status, ordered, clicked), paired in page order."""
    orders = []
    for pg in pages:
        heads = HEAD.findall(pg["text"].replace("\xa0", " ") + "\n")  # the page puts a no-break space after ":"
        k = 0
        for r in pg["rows"]:
            if len(r) == 7 and r[1] != "ข้อมูลร้านค้า":
                code, status, ordered, clicked = heads[k] if k < len(heads) else ("", "", "", "")
                k += 1
                orders.append({"code": code, "status": status, "ordered": ordered, "clicked": clicked,
                               "value": _baht(r[4]), "commission": _baht(r[6]), "items": [_item(r[2])]})
            elif len(r) == 4 and orders:
                orders[-1]["items"].append(_item(r[0]))
    return orders


def save_shopee(order_pages, click_pages, log=print):
    os.makedirs(DEBUG, exist_ok=True)
    json.dump({"orders": order_pages, "clicks": click_pages},
              open(os.path.join(DEBUG, "shopee_raw.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    blocked = [p for p in (order_pages or []) + (click_pages or []) if "ยืนยันตัวตน" in (p.get("text") or "")[:400]]
    if blocked or not order_pages:
        log("Shopee: ติด CAPTCHA/หน้ายืนยันตัวตน — เก็บผลเดิมไว้ ไม่บันทึกทับ")
        return {"blocked": True}
    orders = parse_orders(order_pages)
    total_clicks = 0
    m = re.search(r"ยอดรวม\s*(\d+)", click_pages[0]["text"]) if click_pages else None
    if m:
        total_clicks = int(m.group(1))
    days = {}
    for pg in click_pages:
        for d in re.findall(r"\t(\d{2}-\d{2}-\d{4}) \d{2}:\d{2}:\d{2}\t", pg["text"]):
            days[d] = days.get(d, 0) + 1
    c = db()
    c.execute("CREATE TABLE IF NOT EXISTS aff_summary (k TEXT PRIMARY KEY, v TEXT)")
    summ = {"clicks": total_clicks, "clicks_recent_days": days, "orders": len(orders),
            "pending": round(sum(o["commission"] for o in orders if o["status"] != "ดำเนินการสำเร็จ"), 2),
            "paid": round(sum(o["commission"] for o in orders if o["status"] == "ดำเนินการสำเร็จ"), 2),
            "list": orders, "updated": time.time()}
    c.execute("INSERT OR REPLACE INTO aff_summary (k, v) VALUES ('latest', ?)", (json.dumps(summ, ensure_ascii=False),))
    # an order for the exact product a clip sells → count it on every post of that product
    c.execute("UPDATE post_stats SET orders=NULL, commission=NULL")
    hits = 0
    for o in orders:
        for it in o["items"]:
            if not it["item_id"]:
                continue
            for p in c.execute("SELECT id FROM posts WHERE catalog LIKE ?", ("%\\_" + it["item_id"],)).fetchall():
                c.execute("INSERT INTO post_stats (post_id, orders, commission, shopee_updated) VALUES (?,?,?,?) "
                          "ON CONFLICT(post_id) DO UPDATE SET orders=COALESCE(orders,0)+excluded.orders, "
                          "commission=COALESCE(commission,0)+excluded.commission, shopee_updated=excluded.shopee_updated",
                          (p["id"], it["qty"], o["commission"], time.time()))
                hits += 1
    c.commit()
    log(f"Shopee: คลิก {total_clicks} · คำสั่งซื้อ {len(orders)} · ค่าคอมรอ ฿{summ['pending']:.2f} · ตรงคลิป {hits}")
    return {k: summ[k] for k in ("clicks", "orders", "pending", "paid")} | {"matched": hits}


def summary():
    c = db()
    c.execute("CREATE TABLE IF NOT EXISTS aff_summary (k TEXT PRIMARY KEY, v TEXT)")
    r = c.execute("SELECT v FROM aff_summary WHERE k='latest'").fetchone()
    return json.loads(r["v"]) if r else None
