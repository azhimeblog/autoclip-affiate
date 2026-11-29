# Stage 3: post finished clips as Facebook Reels with the Shopee product pinned (fb.post_reel).
# Rows live in catalog.db table "posts". Posts are scheduled through Facebook's own scheduler, so the run
# itself is quick (≈1-2 min per clip) and the server is free for clip making afterwards.
import datetime as dt, json, os, random, re, sqlite3, threading, time

import auto, catalog, fb

HERE = os.path.dirname(os.path.abspath(__file__))
STOP = threading.Event()
P_WAIT, P_SCHED, P_DONE, P_TEST, P_FAIL = "รอโพสต์", "ตั้งเวลาแล้ว", "โพสต์แล้ว", "ทดสอบผ่าน", "ไม่สำเร็จ"
# failed after Post/Schedule was already pressed: may be live, so never re-run automatically (no duplicates)
P_CHECK = "เช็กในเพจ"
COLS = {"id": "INTEGER PRIMARY KEY AUTOINCREMENT", "batch": "TEXT", "idx": "INTEGER", "catalog": "TEXT",
        "title": "TEXT", "video": "TEXT", "caption": "TEXT", "affiliate": "TEXT", "link_name": "TEXT",
        "when_at": "TEXT", "status": "TEXT", "fb_url": "TEXT", "cart": "INTEGER", "error": "TEXT", "created": "REAL", "posted_at": "REAL",
        "page_id": "INTEGER", "page": "TEXT", "cover": "TEXT",
        "commented": "TEXT"}  # commented: cart link comment state ("" = to do, ok/exists, skip, or the error)  # page: Facebook profile/page name it goes to (NULL = page 1)


def db():
    c = sqlite3.connect(catalog.DB, timeout=30)
    c.row_factory = sqlite3.Row
    c.execute("CREATE TABLE IF NOT EXISTS posts (" + ", ".join(f"{k} {v}" for k, v in COLS.items()) + ")")
    have = {r[1] for r in c.execute("PRAGMA table_info(posts)")}
    for k, v in COLS.items():
        if k not in have:
            c.execute(f"ALTER TABLE posts ADD COLUMN {k} {v}")
            if k == "commented":  # reels posted before this feature: don't comment on them without asking
                c.execute("UPDATE posts SET commented='skip' WHERE status=?", (P_DONE,))
                c.commit()
    return c


def comment_text(r):
    """Cart link comment under the Reel (the clip says "กดตะกร้าล่างคลิป หรือในคอมเมนต์")."""
    return f"{r['link_name'] or '🛒 กดสั่งได้ตรงนี้เลย'} 👉 {r['affiliate']}"


def comment_one(c, r, log):
    """Find the live Reel if needed, then comment the link. Records the outcome in posts.commented."""
    try:
        url = r["fb_url"]
        if not url:
            if r.get("page"):
                fb.switch_profile(r["page"], log)
            url = fb.check_cart(r["caption"], 1, log)["url"]
            if not url:
                log("ยังหารีลไม่เจอ — จะลองใหม่รอบหน้า")
                return False
            c.execute("UPDATE posts SET fb_url=? WHERE id=?", (url, r["id"]))
        res = fb.comment_link(url, comment_text(r), r.get("page"), log)
        c.execute("UPDATE posts SET commented=? WHERE id=?", (res, r["id"]))
        return True
    except Exception as e:
        log(f"คอมเมนต์ลิงก์ไม่สำเร็จ: {str(e)[:200]}")
        c.execute("UPDATE posts SET commented=? WHERE id=?", ("err: " + str(e)[:300], r["id"]))
        return False
    finally:
        c.commit()


def comment_due(log=print, ids=None):
    """Comment the cart link on posts that are live now (scheduled ones after their time) and not commented yet."""
    c = db()
    now = (dt.datetime.now() - dt.timedelta(minutes=5)).strftime("%Y-%m-%d %H:%M")
    rows = [dict(r) for r in c.execute(
        "SELECT * FROM posts WHERE status IN (?,?) AND COALESCE(commented,'')='' AND when_at<=? ORDER BY when_at",
        (P_DONE, P_SCHED, now))]
    if ids:
        rows = [r for r in rows if r["id"] in ids]
    done = 0
    for r in rows:
        if STOP.is_set():
            break
        log(f"คอมเมนต์ลิงก์: {r['link_name']}")
        if comment_one(c, r, log):
            done += 1
            if r["status"] == P_SCHED:
                c.execute("UPDATE posts SET status=? WHERE id=?", (P_DONE, r["id"]))
                c.commit()
        time.sleep(random.uniform(15, 30))
    return {"done": done, "total": len(rows)}


CTA = ["🛒 กดดู {n} ในตะกร้าเลย", "👉 สั่ง {n} ตรงนี้เลย!", "🛒 กดเช็กราคา {n} ล่าสุด", "🔥 ของมันต้องมี! กดดู {n}",
       "👇 กดสั่งเลย ตะกร้าอยู่ตรงนี้", "🛒 จิ้มตรงนี้ ดู {n}"]  # no fake urgency ("ของใกล้หมด") or price claims


def short_name(it):
    """Short product name for the cart link, never cut mid-word. In order: the fast-cut label after "พอเลย!",
    the words after "นี่เลย" in a narrated script, the caption's first hashtag, the title's first whole words."""
    script = it.get("script") or ""
    lines = [l.split("||") for l in script.split("\n") if "||" in l]
    for i, l in enumerate(lines[:-1]):
        if "พอเลย" in l[1]:
            name = lines[i + 1][1].strip()
            if 3 <= len(name) <= 25:
                return name
    for l in script.split("\n"):  # classic story: "นี่เลย หัวฉีดแรงดัน เอามาต่อ..." → "หัวฉีดแรงดัน"
        m = re.search(r"(?:นี่เลย|ตัวช่วยแล้ว|เจอตัวช่วยแล้ว)\s*[,!]?\s*(.+)", l.split("||")[0])
        if m:
            words, name = m.group(1).split(), ""
            for w in words:
                if len((name + " " + w).strip()) > 22:
                    break
                name = (name + " " + w).strip()
            if 3 <= len(name) <= 22:
                return name
    m = re.search(r"#(\S{3,22})", it.get("caption") or "")
    if m:
        return m.group(1)
    t = re.sub(r"【[^】]*】|\[[^\]]*\]|\([^)]*\)", " ", it.get("title") or "")  # drop promo brackets
    words, name = t.split(), ""
    for w in words:  # whole words only (Shopee titles use spaces between phrases)
        if len((name + " " + w).strip()) > 22:
            break
        name = (name + " " + w).strip()
    return name or (words[0][:22] if words else "")


def link_name(it, i=0):
    """Clickable call to action on the pinned cart (the user asked for CTA wording, not the bare name).
    Templates rotate by clip number so a page feed doesn't repeat the same line."""
    n = short_name(it)
    tpl = CTA[i % len(CTA)]
    out = tpl.format(n=n)
    return out if len(out) <= 40 else tpl.format(n="").replace("  ", " ").strip()


def clean_caption(text, link):
    """The pinned product replaces the link in the caption: drop the 🛒 line."""
    out = [l for l in text.strip().split("\n") if not (link and link in l) and not l.startswith("🛒")]
    return "\n".join(out).strip()


def batch_items(bid, page_id=1):
    """Finished clips of a batch with what would be posted (post = this page's row, a clip can go to many pages)."""
    b = auto.load(bid)
    c = db()
    posted = {(r["idx"]): dict(r) for r in c.execute("SELECT * FROM posts WHERE batch=? AND COALESCE(page_id,1)=?"
                                                       " ORDER BY id", (bid, page_id))}
    out = []
    for i, it in enumerate(b["items"]):
        if it.get("status") != "เสร็จ" or not it.get("video"):
            continue
        cap = it.get("caption") or ""
        f = os.path.join(auto.BATCHES, bid, it.get("caption_file") or "")
        if it.get("caption_file") and os.path.exists(f):
            cap = open(f, encoding="utf-8").read()
        out.append({"idx": i, "title": it.get("title", ""), "video": it["video"], "affiliate": it.get("affiliate", ""),
                    "catalog": it.get("catalog"), "link_name": link_name(it, i), "cover": it.get("cover") or "",
                    "caption": clean_caption(cap, it.get("affiliate")), "post": posted.get(i)})
    return out


def slots(n, start, gap_min, day_from="09:00", day_to="22:00"):
    """n posting times from start, gap_min apart, kept inside the daily window (rolls to next morning)."""
    h0, m0 = map(int, day_from.split(":"))
    h1, m1 = map(int, day_to.split(":"))
    t, out = start, []
    while len(out) < n:
        lo = t.replace(hour=h0, minute=m0, second=0, microsecond=0)
        hi = t.replace(hour=h1, minute=m1, second=0, microsecond=0)
        if t < lo:
            t = lo
        if t > hi:
            t = lo + dt.timedelta(days=1)
            continue
        out.append(t)
        t = t + dt.timedelta(minutes=gap_min)
    return out


def queue(bid, rows, start, gap_min, day_from, day_to, now=False, page_id=1):
    """rows: [{idx, caption, link_name}] chosen in the UI. Re-queuing a failed/tested row replaces it.
    Scheduled times continue after the page's last scheduled post, so a new batch keeps the page's daily rhythm."""
    import library
    page = library.get("page", page_id) or {"id": 1, "fb_name": None}
    items = {it["idx"]: it for it in batch_items(bid, page_id)}
    rows = [r for r in rows if int(r["idx"]) in items]
    if not rows:
        raise ValueError("ไม่ได้เลือกคลิป")
    # Facebook only accepts schedules ≥ ~20 min ahead
    start = max(start, dt.datetime.now() + dt.timedelta(minutes=30))
    c = db()
    last = c.execute("SELECT MAX(when_at) FROM posts WHERE COALESCE(page_id,1)=? AND status IN (?,?)",
                     (page_id, P_SCHED, P_WAIT)).fetchone()[0]
    if last and not now:
        start = max(start, dt.datetime.strptime(last, "%Y-%m-%d %H:%M") + dt.timedelta(minutes=gap_min))
    times = [None] * len(rows) if now else slots(len(rows), start, gap_min, day_from, day_to)
    ids = []
    for r, when in zip(rows, times):
        it = items[int(r["idx"])]
        if it["post"] and it["post"]["status"] in (P_SCHED, P_DONE, P_CHECK):
            continue
        c.execute("DELETE FROM posts WHERE batch=? AND idx=? AND COALESCE(page_id,1)=? AND status NOT IN (?,?,?)",
                  (bid, it["idx"], page_id, P_SCHED, P_DONE, P_CHECK))
        cur = c.execute("INSERT INTO posts (batch, idx, catalog, title, video, caption, affiliate, link_name, when_at,"
                        " status, error, created, page_id, page, cover) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                        (bid, it["idx"], it["catalog"], it["title"], it["video"], r.get("caption") or it["caption"],
                         it["affiliate"], (r.get("link_name") or it["link_name"])[:60],
                         when.strftime("%Y-%m-%d %H:%M") if when else "", P_WAIT, "", time.time(),
                         page_id, page.get("fb_name"), it.get("cover") or ""))
        ids.append(cur.lastrowid)
    c.commit()
    return ids


def listing(bid=None, page_id=None):
    c = db()
    q, a = "SELECT * FROM posts WHERE 1=1", ()
    if bid:
        q, a = q + " AND batch=?", a + (bid,)
    if page_id:
        q, a = q + " AND COALESCE(page_id,1)=?", a + (page_id,)
    return [dict(r) for r in c.execute(q + " ORDER BY when_at, id", a)]


def cancel(ids):
    c = db()
    c.executemany("DELETE FROM posts WHERE id=? AND status IN (?,?,?)", [(i, P_WAIT, P_TEST, P_FAIL) for i in ids])
    c.commit()


def run(ids=None, dry_run=False, ai_label=True, log=print):
    """Post every waiting row (or the given ids). dry_run fills everything but never presses Post."""
    STOP.clear()
    c = db()
    rows = [dict(r) for r in c.execute("SELECT * FROM posts WHERE status IN (?,?,?) ORDER BY when_at, id",
                                       (P_WAIT, P_TEST, P_FAIL))]
    if ids:
        rows = [r for r in rows if r["id"] in ids]
    done = 0
    for n, r in enumerate(rows):
        if STOP.is_set():
            log("หยุดตามที่สั่ง")
            break
        tag = f"[{n + 1}/{len(rows)}] {r['link_name']}"
        log(tag)
        video = os.path.join(auto.BATCHES, r["batch"], r["video"])
        when = dt.datetime.strptime(r["when_at"], "%Y-%m-%d %H:%M") if r["when_at"] else None
        if when and when < dt.datetime.now() + dt.timedelta(minutes=20):
            when = None  # slot already passed: publish now instead of failing
        shot = (os.path.join(os.path.dirname(video), "post.png") if os.path.isabs(r["video"])  # drama episode
                else os.path.join(auto.BATCHES, r["batch"], f"post_{r['idx'] + 1:03d}.png"))
        pressed = []
        try:
            res = fb.post_reel(video, r["caption"], r["affiliate"], r["link_name"], when, ai_label, dry_run, shot,
                               lambda m: log(f"{tag}: {m}"), pressed, r.get("page"),
                               os.path.join(auto.BATCHES, r["batch"], r["cover"]) if r.get("cover") else None)
            st = P_TEST if dry_run else (P_SCHED if res["done"] == "Schedule" else P_DONE)
            c.execute("UPDATE posts SET status=?, error='', posted_at=?, when_at=? WHERE id=?",
                      (st, None if dry_run else time.time(),
                       when.strftime("%Y-%m-%d %H:%M") if when else (r["when_at"] if dry_run else
                                                                        dt.datetime.now().strftime("%Y-%m-%d %H:%M")),
                       r["id"]))
            if not dry_run and res.get("done") == "Post" and r["affiliate"]:  # no cart/comment for drama
                time.sleep(20)
                chk = fb.check_cart(r["caption"], 3, lambda m: log(f"{tag}: {m}"))
                c.execute("UPDATE posts SET fb_url=?, cart=?, error=? WHERE id=?", (chk["url"], int(chk["cart"]),
                          "" if chk["cart"] else "Facebook ยังไม่แสดงตะกร้า — เช็กในแอป", r["id"]))
                log(f"{tag}: " + ("ตะกร้าขึ้นแล้ว ✓" if chk["cart"] else "⚠ ยังไม่เห็นตะกร้า"))
                c.commit()
                if chk["url"]:
                    comment_one(c, {**r, "fb_url": chk["url"]}, lambda m: log(f"{tag}: {m}"))
            c.commit()  # before catalog opens its own connection, or SQLite says "database is locked"
            if not dry_run and r["catalog"]:
                catalog.set_field([r["catalog"]], status=catalog.S_POST)
            done += 1
        except Exception as e:
            st = P_CHECK if pressed else P_FAIL
            log(f"{tag}: {st} — {str(e)[:200]}")
            c.execute("UPDATE posts SET status=?, error=? WHERE id=?", (st, str(e)[:400], r["id"]))
            if "ล็อกอิน" in str(e):
                c.commit()
                break
        c.commit()
        if n + 1 < len(rows) and not dry_run:
            time.sleep(random.uniform(60, 120) if not when else random.uniform(20, 40))  # not machine-gun uploads
    return {"done": done, "total": len(rows), "dry_run": dry_run}


def queue_drama(job_dir, page_id, when=None, caption=None):
    """Queue a finished drama episode for posting: no cart, no link comment, its own page (library pages)."""
    import library
    ep = json.load(open(os.path.join(job_dir, "episode.json"), encoding="utf-8"))
    page = library.get("page", page_id) or {"fb_name": None}
    c = db()
    job = os.path.basename(job_dir)
    old = c.execute("SELECT id, status FROM posts WHERE batch=? AND COALESCE(page_id,1)=? ORDER BY id DESC",
                    (job, page_id)).fetchone()
    if old and old["status"] in (P_SCHED, P_DONE, P_CHECK):
        raise ValueError("ตอนนี้โพสต์/ตั้งเวลาลงเพจนี้ไปแล้ว")
    c.execute("DELETE FROM posts WHERE batch=? AND COALESCE(page_id,1)=? AND status NOT IN (?,?,?)",
              (job, page_id, P_SCHED, P_DONE, P_CHECK))
    cur = c.execute("INSERT INTO posts (batch, idx, title, video, caption, affiliate, link_name, when_at, status, error,"
                    " created, page_id, page, cover, commented) VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)",
                    (job, 0, ep.get("title", ""), os.path.join(job_dir, "final.mp4"), caption or ep.get("caption", ""),
                     "", ep.get("title", "")[:60], when.strftime("%Y-%m-%d %H:%M") if when else "", P_WAIT, "",
                     time.time(), page_id, page.get("fb_name"),
                     os.path.join(job_dir, "cover.jpg") if ep.get("cover") else "", "skip"))
    c.commit()
    return cur.lastrowid
