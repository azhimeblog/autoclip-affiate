# Facebook page cover 1640x624 with the page name in Kanit (rendered by Chrome so Thai marks stay correct).
# Text stays inside x 300..1340 because the phone app crops the sides of the cover.
import os, pathlib, subprocess, sys, tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
BASE = HERE
FONTS = os.path.join(HERE, "..", "fonts")
CHROME = r"C:\Program Files\Google\Chrome\Application\chrome.exe"
# usage: make_cover.py [folder] [line1] [line2] [tagline] [bg-position] [line1 colour] [line2 colour]
A = sys.argv[1:] + [None] * 7
HERE = os.path.join(BASE, A[0]) if A[0] else BASE
l1, l2 = A[1] or "บ้านสวย", A[2] or "ด้วยมือเรา"
pos, c1, c2 = A[4] or "center 62%", A[5] or "#2f4a2c", A[6] or "#c4602f"
tag = A[3] or "แต่งบ้าน · จัดสวน · ของดีที่ทำเองได้"
uri = lambda p: pathlib.Path(os.path.abspath(p)).as_uri()
html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
@font-face{{font-family:KB;src:url('{uri(os.path.join(BASE, "..", "fonts", "Kanit-Black.ttf"))}')}}
@font-face{{font-family:KD;src:url('{uri(os.path.join(BASE, "..", "fonts", "Kanit-Bold.ttf"))}')}}
html,body{{margin:0;width:1640px;height:624px;overflow:hidden}}
.bg{{position:absolute;inset:0;background:url('{uri(os.path.join(HERE, "cover_bg.png"))}') {pos}/cover no-repeat}}
.txt{{position:absolute;left:310px;top:0;bottom:0;display:flex;flex-direction:column;justify-content:center;gap:14px}}
.n{{font-family:KB;font-size:104px;line-height:1.12;color:{c1};letter-spacing:.5px}}
.n span{{color:{c2}}}
.t{{font-family:KD;font-size:40px;color:#5b4a36;background:rgba(255,250,240,.75);border-radius:999px;padding:6px 26px;align-self:flex-start}}
</style></head><body><div class="bg"></div><div class="txt">
<div class="n">{l1}<br><span>{l2}</span></div><div class="t">{tag}</div></div></body></html>"""
tmp = tempfile.mkdtemp()
f = os.path.join(tmp, "c.html")
open(f, "w", encoding="utf-8").write(html)
out = os.path.join(HERE, "cover.png")
subprocess.run([CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={tmp}\\p",
                "--window-size=1640,624", "--force-device-scale-factor=1", f"--screenshot={out}", uri(f)],
               check=True, capture_output=True, timeout=60)
print(out)
