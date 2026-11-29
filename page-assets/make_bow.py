# Profile (1080x1080) + cover (1640x624) for the women's review page "โบว์ป้ายยา", rendered by headless Chrome
# so Thai marks stay correct. Cover text and face stay inside x 300..1340 (the phone app crops the sides).
import os, pathlib, subprocess, tempfile

HERE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bow")
FONTS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fonts")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
uri = lambda p: pathlib.Path(os.path.abspath(p)).as_uri()
MODEL = uri(os.path.join(HERE, "model.png"))
PROF_AI = uri(os.path.join(HERE, "profile_ai.png"))
COVER_AI = uri(os.path.join(HERE, "cover_ai_bg.png"))
FACES = f"""@font-face{{font-family:KB;src:url('{uri(os.path.join(FONTS, "Kanit-Black.ttf"))}')}}
@font-face{{font-family:KD;src:url('{uri(os.path.join(FONTS, "Kanit-Bold.ttf"))}')}}"""

PROFILE = f"""<!doctype html><html><head><meta charset="utf-8"><style>{FACES}
html,body{{margin:0;width:1080px;height:1080px;overflow:hidden;background:#ff8cc6}}
.ph{{position:absolute;inset:0;background:url('{PROF_AI}') 50% 40%/112% auto no-repeat}}
.tag{{position:absolute;left:50%;bottom:64px;transform:translateX(-50%);font-family:KB;font-size:84px;color:#fff;
background:#e8507a;border-radius:999px;padding:4px 54px 14px;box-shadow:0 8px 24px rgba(160,40,80,.35);white-space:nowrap}}
</style></head><body><div class="ph"></div><div class="tag">โบว์ป้ายยา</div></body></html>"""

COVER = f"""<!doctype html><html><head><meta charset="utf-8"><style>{FACES}
html,body{{margin:0;width:1640px;height:624px;overflow:hidden;background:url('{COVER_AI}') 150px -40px/1560px auto no-repeat,linear-gradient(#fdd1e3,#fdb7d1 40%,#f9a9cd 75%,#fdc4cf)}}
.seam{{position:absolute;left:110px;top:0;bottom:0;width:90px;background:linear-gradient(90deg,transparent,rgba(253,190,215,.0))}}
.txt{{position:absolute;left:310px;top:0;bottom:0;display:flex;flex-direction:column;justify-content:center;gap:18px}}
.n{{font-family:KB;font-size:116px;line-height:1.02;white-space:nowrap;color:#fff;-webkit-text-stroke:10px #e0306a;paint-order:stroke fill;
text-shadow:0 8px 18px rgba(170,30,80,.35)}}
.s{{font-family:KD;font-size:44px;color:#8a1f48}}
.t{{font-family:KB;font-size:32px;white-space:nowrap;color:#fff;background:linear-gradient(90deg,#ff4f8b,#ff7a59);border-radius:999px;
padding:8px 30px 12px;align-self:flex-start;box-shadow:0 6px 16px rgba(200,40,90,.35)}}
</style></head><body>
<div class="txt"><div class="n">โบว์ป้ายยา</div><div class="s">ของใช้สาวๆ · บิวตี้ · แฟชั่น</div>
<div class="t">🛒 ของดีใน Shopee กดตะกร้าเลย!</div></div></body></html>"""


def shot(html, out, w, h):
    tmp = tempfile.mkdtemp()
    f = os.path.join(tmp, "p.html")
    open(f, "w", encoding="utf-8").write(html)
    subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}\\p",
                    f"--window-size={w},{h}", "--force-device-scale-factor=1", f"--screenshot={out}", uri(f)],
                   check=True, capture_output=True, timeout=60)
    print(out)


shot(PROFILE, os.path.join(HERE, "profile.png"), 1080, 1080)
shot(COVER, os.path.join(HERE, "cover.png"), 1640, 624)
