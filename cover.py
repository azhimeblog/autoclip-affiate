# Reel cover (thumbnail) in the high-CTR style the user showed: a real frame of the presenter/product,
# a white proof card on top (big red number), and a huge outlined headline (yellow keyword).
# Laid out in HTML and shot with headless Chrome: PIL here has no raqm, so Thai marks would be misplaced.
import html, json, os, shutil, subprocess, tempfile

import meta, pipeline

HERE = os.path.dirname(os.path.abspath(__file__))
FONTS = os.path.join(HERE, "fonts")

TPL = """<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{font-family:K;src:url('%(kanit)s')}
@font-face{font-family:KB;src:url('%(kanitb)s')}
html,body{margin:0;width:1080px;height:1920px;overflow:hidden;background:#111}
.bg{position:absolute;inset:0;background:url('%(frame)s') center/cover;filter:saturate(1.15) contrast(1.05)}
.shade{position:absolute;inset:0;background:linear-gradient(180deg,rgba(0,0,0,.05) 0%%,rgba(0,0,0,.0) 30%%,rgba(0,0,0,.35) 52%%,rgba(0,0,0,.1) 70%%,rgba(0,0,0,0) 100%%)}
.card{position:absolute;left:90px;right:90px;top:150px;background:#fff;border-radius:34px;padding:30px 36px;
 display:flex;align-items:center;gap:30px;box-shadow:0 14px 40px rgba(0,0,0,.35)}
.card img{width:190px;height:190px;object-fit:cover;border-radius:22px;flex:none}
.lab{font:600 38px KB;color:#7a7a7a;margin-bottom:6px}
.val{font:900 76px K;color:#e8262b;line-height:1.05}
.head{position:absolute;left:40px;right:40px;top:%(top)dpx;text-align:center;font-family:K;line-height:1.18}
.l{display:block;margin:0 0 18px;color:#fff;paint-order:stroke fill;-webkit-text-stroke:16px #000;text-shadow:0 8px 0 rgba(0,0,0,.45)}
.k{font-size:%(ksize)dpx;color:#fff}
.m{font-size:%(msize)dpx}
.y{color:#ffd400;font-size:1.12em}
.m{word-break:keep-all}
.a{font-size:%(asize)dpx;color:#ffd400}
</style></head><body><div class="bg"></div><div class="shade"></div>
%(card)s
<div class="head">%(lines)s</div></body></html>"""


def _fit(text, base, width_chars):
    """Shrink a line's font size so long Thai lines stay on one row (rough: Thai glyph ≈ 0.55 em)."""
    n = max(1, len(text))
    return int(min(base, 1000 / (n * 0.62)))


def make(out, frame, hook, proof_label="", proof_value="", product_img=None):
    kicker, before, kw, after, answer = pipeline.split_hook(hook)
    e = html.escape
    main = f"{e(before)}<span class='y'>{e(kw)}</span>{e(after)}" if kw else e(before)
    main_len = len(before + kw + after)
    lines = ""
    if len(kicker) > 22:
        kicker = ""  # a long kicker shrinks to unreadable small print: the big main line carries the cover alone
    if kicker:
        lines += f"<span class='l k'>{e(kicker)}</span>"
    lines += f"<span class='l m'>{main}</span>"
    if answer:
        lines += f"<span class='l a'>{e(answer)}</span>"
    card = ""
    if proof_value:
        img = f"<img src='{_url(product_img)}'>" if product_img and os.path.exists(product_img) else ""
        card = (f"<div class='card'>{img}<div><div class='lab'>{e(proof_label)}</div>"
                f"<div class='val'>{e(proof_value)}</div></div></div>")
    page = TPL % {"kanit": _url(os.path.join(FONTS, "Kanit-Black.ttf")), "kanitb": _url(os.path.join(FONTS, "Kanit-Bold.ttf")),
                  "frame": _url(frame), "card": card, "lines": lines, "top": 520 if card else 300,
                  "ksize": _fit(kicker, 100, 18), "msize": min(156, int(2050 / (max(1, main_len) * 0.6))),  # fits in 2 lines, no orphan word
                  "asize": _fit(answer, 120, 16)}
    tmp = tempfile.mkdtemp(prefix="cover_")
    try:
        f = os.path.join(tmp, "c.html")
        open(f, "w", encoding="utf-8").write(page)
        png = os.path.join(tmp, "c.png")
        subprocess.run([meta.CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}\\p",
                        "--allow-file-access-from-files", "--window-size=1080,1920", "--virtual-time-budget=3000",
                        f"--screenshot={png}", _url(f)], capture_output=True, timeout=90)
        if not os.path.exists(png):
            raise RuntimeError("ทำภาพปกไม่สำเร็จ (Chrome headless)")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", png, "-q:v", "2", out], check=True)
    finally:
        shutil.rmtree(tmp, ignore_errors=True)
    return out


def _url(p):
    return "file:///" + os.path.abspath(p).replace("\\", "/")


def frame_for(job, t=None):
    """A clean frame (no overlays) from base.mp4: the product-name scene, just after "พอเลย!"."""
    tl = json.load(open(os.path.join(job, "timeline.json"), encoding="utf-8"))
    if t is None:
        labels, cues = tl.get("labels") or [], tl["cues"]
        stop = next((i for i, l in enumerate(labels) if "พอเลย" in l), 0)
        c = cues[min(stop + 1, len(cues) - 1)]
        t = c["start"] + 0.75 * (c["end"] - c["start"])
    out = os.path.join(job, "cover_frame.jpg")
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", os.path.join(job, "base.mp4"),
                    "-frames:v", "1", "-q:v", "2", out], check=True)
    return out


def proof(info, sold_text=""):
    """('label', 'value') for the card: rating + reviews, else sold count. Never a price."""
    r, n = info.get("rating"), info.get("reviews")
    if r and n and n >= 20:
        return "คะแนนรีวิวบน Shopee", f"★ {r:.1f} · {n:,} รีวิว"
    if sold_text:
        return "ยอดขายบน Shopee", f"ขายแล้ว {pipeline.label_digits(sold_text)}"
    return "", ""
