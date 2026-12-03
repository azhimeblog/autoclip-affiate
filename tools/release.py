# Publish a new SORADADAUTO version: every installed copy (the tray agent) picks it up within 6 hours.
#
#   python -X utf8 tools/release.py            bump the patch number (1.0.3 -> 1.0.4)
#   python -X utf8 tools/release.py 1.1.0      a chosen version
#
# Steps: needs a clean, pushed-able main; writes VERSION, builds dist/SORADADAUTO-Setup.exe (installer/build.ps1),
# commits, tags vX.Y.Z, pushes both, creates the GitHub release with notes from the commits since the last tag
# and attaches the setup exe. The GitHub token comes from git's own credential helper (the one `git push` uses);
# it is only held in memory for the API calls.
import json, os, re, subprocess, sys, urllib.request

AC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = "azhimeblog/autoclip-affiate"
os.chdir(AC)


def git(*a, check=True):
    r = subprocess.run(["git", *a], capture_output=True, text=True, encoding="utf-8")
    if check and r.returncode:
        sys.exit(f"git {' '.join(a)} failed:\n{r.stderr}")
    return r.stdout.strip()


def token():
    r = subprocess.run(["git", "credential", "fill"], input="protocol=https\nhost=github.com\n\n",
                       capture_output=True, text=True)
    t = dict(l.split("=", 1) for l in r.stdout.splitlines() if "=" in l).get("password")
    if not t:
        sys.exit("ไม่มีสิทธิ์ GitHub ใน git credential — push ด้วย git สักครั้งก่อน")
    return t


def api(url, tok, body=None, data=None, ctype="application/json"):
    req = urllib.request.Request(url, data=data if data is not None else (json.dumps(body).encode() if body else None),
                                 headers={"Authorization": f"Bearer {tok}", "Accept": "application/vnd.github+json",
                                          "Content-Type": ctype, "User-Agent": "SORADADAUTO-release"})
    return json.loads(urllib.request.urlopen(req, timeout=300).read() or b"{}")


def main():
    if git("rev-parse", "--abbrev-ref", "HEAD") != "main":
        sys.exit("ต้องอยู่บน branch main")
    if [l for l in git("status", "--porcelain").splitlines() if not l.endswith("autoclip.db")]:
        sys.exit("มีไฟล์ที่ยังไม่ได้ commit — commit ก่อน แล้วค่อยออกเวอร์ชัน")
    cur = open("VERSION", encoding="utf-8").read().strip()
    if len(sys.argv) > 1:
        new = sys.argv[1].lstrip("v")
    else:
        a, b, c = map(int, cur.split("."))
        new = f"{a}.{b}.{c + 1}"
    if not re.fullmatch(r"\d+\.\d+\.\d+", new):
        sys.exit("เวอร์ชันต้องเป็นแบบ 1.2.3")
    last = git("describe", "--tags", "--abbrev=0", check=False)
    notes = git("log", "--pretty=- %s", f"{last}..HEAD" if last else "-20")

    open("VERSION", "w", encoding="utf-8").write(new + "\n")
    subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File", "installer/build.ps1"], check=True)
    git("add", "VERSION")
    if git("diff", "--cached", "--name-only"):  # the first release keeps the VERSION already committed
        git("commit", "-m", f"Release v{new}")
    git("tag", "-a", f"v{new}", "-m", f"SORADADAUTO v{new}")
    git("push", "origin", "main")
    git("push", "origin", f"v{new}")

    tok = token()
    rel = api(f"https://api.github.com/repos/{REPO}/releases", tok, {
        "tag_name": f"v{new}", "name": f"SORADADAUTO v{new}",
        "body": "ติดตั้งครั้งแรก: ดาวน์โหลด SORADADAUTO-Setup.exe แล้วเปิด (Windows อาจเตือน — กด More info → Run anyway)\n"
                "เครื่องที่ติดตั้งแล้วอัปเดตเองภายใน 6 ชั่วโมง เมื่อไม่มีงานค้าง\n\n" + (notes or "")})
    exe = os.path.join("dist", "SORADADAUTO-Setup.exe")
    up = rel["upload_url"].split("{")[0] + "?name=SORADADAUTO-Setup.exe"
    api(up, tok, data=open(exe, "rb").read(), ctype="application/octet-stream")
    print(f"ออก v{new} แล้ว: {rel['html_url']}")


if __name__ == "__main__":
    main()
