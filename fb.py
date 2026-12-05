# Facebook Reels posting in the same Chrome profile as meta.ai (user's own login).
import os, re, time

import meta


def _tab(url=None):
    """Facebook tab for this lane. If Chrome dropped this thread's connection ("Target page, context or browser has
    been closed"), reconnect once and try again; nothing has been uploaded yet at this point, so it is safe."""
    try:
        return _tab1(url)
    except Exception as e:
        if "has been closed" not in str(e):
            raise
        meta._T.browser = None  # _context() reconnects on the next call
        return _tab1(url)


def _tab1(url=None):
    ctx = meta._context()
    for p in ctx.pages:
        if not p.is_closed() and "facebook.com" in p.url and "login" not in p.url:
            if url:
                p.goto(url, wait_until="domcontentloaded")
            return p
    p = ctx.new_page()
    p.goto(url or "https://www.facebook.com/", wait_until="domcontentloaded")
    return p


def look(out_png, url=None, clicks=(), wait=4):
    """Debug helper: open url, click elements by visible text in order, screenshot, list buttons."""
    p = _tab(url)
    time.sleep(wait)
    for c in clicks:
        if c.startswith("role:"):
            _, role, name = c.split(":", 2)
            p.get_by_role(role, name=name).first.click(timeout=8000)
        elif c.startswith("dupload:"):
            p.locator("[role=dialog] input[type=file]").last.set_input_files(c[8:])
        elif c.startswith("upload:"):
            p.locator("input[type=file]").first.set_input_files(c[7:])
        elif c.startswith("nth:"):  # nth:css:index
            _, idx, css = c.split(":", 2)
            p.locator(css).nth(int(idx)).click(timeout=8000)
        elif c.startswith("hover:"):  # menus whose submenus open on hover (Business Suite "Manage post")
            p.get_by_text(c[6:], exact=False).first.hover(timeout=8000)
        elif c.startswith("key:"):
            p.keyboard.press(c[4:])
        elif c.startswith("type:"):
            p.keyboard.type(c[5:])
        elif c.startswith("goto:"):
            p.goto(c[5:], wait_until="domcontentloaded")
        elif c.startswith("css:"):
            p.locator(c[4:]).first.click(timeout=8000)
        else:
            p.get_by_text(c, exact=False).first.click(timeout=8000)
        time.sleep(wait)
    p.bring_to_front()
    try:
        p.screenshot(path=out_png, timeout=10000, animations="disabled")
    except Exception as e:
        print("screenshot", e)
    btns = p.evaluate("""() => [...document.querySelectorAll('[role=button],a[href],[role=menuitem],[role=tab],input,[contenteditable]')]
        .filter(e => e.offsetParent).map(e => (e.getAttribute('aria-label') || e.innerText || e.placeholder || '').trim().slice(0, 50))
        .filter(Boolean)""")
    inputs = p.evaluate("""() => [...document.querySelectorAll('input,[contenteditable=true],[role=textbox],[role=combobox],[role=spinbutton]')]
        .filter(e => e.offsetParent).map(e => [e.tagName, e.type||'', e.getAttribute('role')||'', e.getAttribute('aria-label')||e.placeholder||'', e.value||e.innerText||''].join(' | '))""")
    reels = p.evaluate("""() => [...new Set([...document.querySelectorAll('a[href*="/reel/"]')].map(a => a.href.split('?')[0]))]""")
    return {"url": p.url, "text": p.evaluate("() => document.body.innerText.slice(0, 3000)"), "reels": reels, "inputs": inputs, "buttons": list(dict.fromkeys(btns))[:150]}


CREATE = "https://www.facebook.com/reels/create/?surface=ADDL_PROFILE_PLUS"
LANG_URL = "https://www.facebook.com/settings/?tab=language"


def _ensure_english(p):
    """Every button AutoClip presses is found by its English text, so a Thai (or other) Facebook UI breaks
    switching profiles and posting halfway. Stop early with a clear fix instead."""
    try:
        lang = (p.evaluate("() => document.documentElement.lang") or "").lower()
    except Exception:
        return
    if lang and not lang.startswith("en"):
        raise RuntimeError(
            f"Facebook ของบัญชีนี้แสดงเป็นภาษา '{lang}' แต่ SORADADAUTO กดปุ่ม Facebook ได้เฉพาะเมนูภาษาอังกฤษ — "
            "เปลี่ยนภาษา Facebook เป็น English (US) ก่อน: หน้าแรก SORADADAUTO → เมนูล็อกอิน → 'ตั้งภาษา Facebook เป็น English' "
            "(หรือ Facebook → การตั้งค่า → ภาษาและภูมิภาค → ภาษาของ Facebook) แล้วสั่งโพสต์ใหม่")


def _vis(p, css):
    return p.locator(css + " >> visible=true").first


def _wait_for(p, fn, timeout, what):
    end = time.time() + timeout
    while time.time() < end:
        try:
            if fn():
                return
        except Exception:
            pass
        time.sleep(1)
    raise RuntimeError(f"รอ{what}นานเกินไป")


def post_reel(video, caption, product_link, link_name="", when=None, ai_label=True, dry_run=False,
              shot=None, log=print, pressed=None, page=None, cover=None):
    """Upload one Reel from the Facebook web composer of the logged-in profile, pin the Shopee affiliate
    product (Add product → URL must be the s.shopee.co.th affiliate link; full product URLs are refused),
    optionally schedule it (when = datetime), then press Post/Schedule. dry_run stops just before that."""
    p = _tab()
    p.on("dialog", lambda d: d.accept())  # "leave page?" from an unfinished draft
    if page:
        switch_profile(page, log)
    log("เปิดหน้าสร้าง Reel")
    for i in range(3):  # a reel page left open can redirect mid-load ("interrupted by another navigation")
        try:
            p.goto(CREATE, wait_until="domcontentloaded")
            break
        except Exception:
            if i == 2:
                raise
            time.sleep(3)
    p.bring_to_front()
    if "login" in p.url:
        raise RuntimeError("Facebook หลุดล็อกอิน — กดปุ่มล็อกอิน Facebook ก่อน")
    _ensure_english(p)
    _wait_for(p, lambda: p.locator("input[type=file]").count() > 0, 40, "ช่องอัปโหลดวิดีโอ")
    log("อัปโหลดคลิป")
    p.locator("input[type=file]").first.set_input_files(video)
    nxt = p.get_by_role("button", name="Next", exact=True)
    _wait_for(p, lambda: nxt.first.is_visible() and nxt.first.get_attribute("aria-disabled") != "true", 180,
              "อัปโหลดคลิป")
    time.sleep(2)
    # Two composer layouts exist: profile-style (Next → Next → settings with caption) and the page-style one
    # (caption box already on the edit screen, one Next, separate Schedule button).
    box = p.get_by_role("textbox", name="Describe your reel...")
    page_style = box.first.is_visible()
    if page_style:
        _type_caption(p, box, caption, log)
        if cover and os.path.exists(cover):
            _set_cover(p, cover, log, ("Choose cover",))
            cover = None  # done here, before Next
        nxt.first.click()
        _wait_for(p, lambda: p.get_by_text("Add product", exact=True).first.is_visible(), 40, "หน้าตั้งค่า Reel")
    else:
        nxt.first.click()
        time.sleep(3)
        _wait_for(p, lambda: nxt.first.is_visible(), 30, "ปุ่ม Next หน้าแก้ไข")
        nxt.first.click()
        _wait_for(p, lambda: box.first.is_visible(), 40, "หน้าตั้งค่า Reel")
        _type_caption(p, box, caption, log)

    if cover and os.path.exists(cover):
        _set_cover(p, cover, log)

    if product_link:  # drama episodes go up without a cart
        log("ปักตะกร้า Shopee")
        addp = p.get_by_text("Add product", exact=True)
        try:  # on some pages the option shows up a little after the caption screen settles
            _wait_for(p, lambda: addp.first.is_visible(), 30, "ปุ่ม Add product")
        except RuntimeError:
            dbg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs", "fbtest")
            os.makedirs(dbg, exist_ok=True)
            p.screenshot(path=os.path.join(dbg, "noaddproduct.png"))
            open(os.path.join(dbg, "noaddproduct.txt"), "w", encoding="utf-8").write(p.evaluate(
                "() => [...document.querySelectorAll('[role=button],[role=switch],[role=link]')].filter(e => e.offsetParent)"
                ".map(e => (e.getAttribute('aria-label')||e.innerText||'').trim().replace(/\\s+/g,' ').slice(0,60)).filter(Boolean).join('\\n')"))
            raise
        addp.first.click()
        url = p.get_by_role("textbox", name="URL")
        signup = p.get_by_text("Sign up to turn your style into earnings")
        # Since 2026-11-26 Facebook first asks "Add product" (own shop) or "Add affiliate product"
        aff = p.get_by_text("Add affiliate product", exact=True)
        try:
            _wait_for(p, lambda: aff.first.is_visible() or url.first.is_visible() or signup.first.is_visible(), 15,
                      "เมนูเพิ่มสินค้า")
            if aff.first.is_visible():
                aff.first.click()
        except RuntimeError:
            pass
        try:
            _wait_for(p, lambda: url.first.is_visible() or signup.first.is_visible(), 20, "ช่องลิงก์สินค้า")
        except RuntimeError:  # Facebook changed the Add product dialog: keep evidence for fixing the selectors
            dbg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs", "fbtest")
            os.makedirs(dbg, exist_ok=True)
            p.screenshot(path=os.path.join(dbg, "addproduct.png"))
            info = p.evaluate("""() => [...document.querySelectorAll('[role=dialog] input,[role=dialog] [role=textbox],[role=dialog] [role=button],[role=dialog] [role=tab],[role=dialog] [role=radio]')]
                .filter(e => e.offsetParent).map(e => [e.tagName, e.getAttribute('role')||'', e.getAttribute('aria-label')||e.placeholder||'', (e.innerText||'').slice(0,40)].join(' | '))""")
            open(os.path.join(dbg, "addproduct.txt"), "w", encoding="utf-8").write(
                "\n".join(info) + "\n\n" + p.evaluate("() => [...document.querySelectorAll('[role=dialog]')].map(d => d.innerText).join('\\n----\\n')"))
            raise
        if not url.first.is_visible():
            p.keyboard.press("Escape")
            raise RuntimeError("เพจนี้ยังไม่ได้สมัคร Affiliate ของ Facebook — สลับไปเป็นเพจนี้แล้วไปที่ Creator Dashboard → "
                               "Monetisation → Affiliate partnerships → ผูก Shopee ก่อน (ต้องกดยอมรับเงื่อนไขเอง)")
        url.first.click()
        p.keyboard.insert_text(product_link)
        _wait_for(p, lambda: p.get_by_text("Shop now", exact=True).first.is_visible(), 30,
                  "Facebook ตรวจลิงก์สินค้า (ลิงก์ต้องเป็น s.shopee.co.th ของคุณ)")
        if link_name:
            p.get_by_role("textbox", name="Link name (optional)").first.click()
            p.keyboard.insert_text(link_name[:60])
        time.sleep(1)
        # the "Add affiliate product" modal isn't always marked role=dialog: take the visible Save button anywhere
        save = p.locator('[aria-label="Save"] >> visible=true').or_(
            p.get_by_role("button", name="Save", exact=True)).or_(p.get_by_text("Save", exact=True))
        try:
            _wait_for(p, lambda: any(save.nth(i).is_visible() for i in range(save.count())), 15, "ปุ่มบันทึกสินค้า")
        except RuntimeError:
            dbg = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs", "fbtest")
            p.screenshot(path=os.path.join(dbg, "nosave.png"))
            open(os.path.join(dbg, "nosave.txt"), "w", encoding="utf-8").write(p.evaluate(
                "() => [...document.querySelectorAll('[role=dialog] [role=button],[role=dialog] input,[role=dialog] [role=textbox]')].filter(e => e.offsetParent)"
                ".map(e => (e.getAttribute('aria-label')||e.innerText||e.placeholder||'').trim().replace(/\\s+/g,' ').slice(0,60)).join('\\n')"))
            raise
        next(save.nth(i) for i in range(save.count() - 1, -1, -1) if save.nth(i).is_visible()).click()
        _wait_for(p, lambda: p.get_by_text("Affiliate product added.").first.is_visible(), 20, "บันทึกสินค้า")

    if ai_label and not _ai_label(p, False):
        log("ติดป้าย AI")
        _ai_label(p, True)
        time.sleep(1)
        if not _ai_label(p, False):
            raise RuntimeError("เปิดป้าย AI ไม่ได้")

    try:
        _wait_for(p, lambda: p.get_by_text("safe to publish").first.is_visible(), 900, "Facebook ตรวจคลิป")  # 420 s ran out on some page-6 clips
    except RuntimeError:
        # Some clips sit on "Checking for copyrighted content" for good while Schedule stays usable.
        # A still-running check (no match found) is let through; anything else is kept and raised.
        if p.get_by_text("Checking for copyrighted content").first.is_visible():
            log("Facebook ยังตรวจลิขสิทธิ์ไม่จบหลัง 15 นาที (ยังไม่เจอปัญหา) — ตั้งเวลาต่อ")
        else:
            try:  # keep what Facebook showed instead, to see why
                p.screenshot(path=os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs", "fbtest",
                                               "fbcheck_timeout.png"))
            except Exception:
                pass
            raise
    if when:
        log(f"ตั้งเวลา {when:%d/%m %H:%M}")
        opt = p.get_by_text("Scheduling options", exact=True)
        direct = not (opt.count() and opt.first.is_visible())  # page-style: "Schedule for later" books it at once
        if direct:
            _vis(p, '[role=button]:has-text("Schedule")').click()
        else:
            opt.first.click()
        _fill_when(p, when)
        if direct:
            if shot:
                p.screenshot(path=shot)
            if dry_run:
                p.keyboard.press("Escape")
                log("ทดสอบเสร็จ — ไม่ได้กด Schedule for later")
                return {"dry_run": True, "button": "Schedule"}
            if pressed is not None:
                pressed.append("Schedule")  # from here a failure may still have booked it: never auto-retry
            sfl = p.locator('[role=button]:has-text("Schedule for later") >> visible=true')
            done = p.locator('[role=dialog] [role=button]:has-text("Done") >> visible=true').or_(
                p.get_by_role("button", name="Done", exact=True))
            if sfl.count():  # layout A: "Schedule for later" is itself the booking button
                log("กด Schedule for later")
                btn = sfl.first
                btn.click()
                _wait_for(p, lambda: not btn.is_visible(), 120, "Facebook ตั้งเวลา")
                time.sleep(4)
                return {"done": "Schedule", "url": p.url}
            # layout B (newer pages): radio "Schedule for later" + Done, then the bottom button reads "Schedule"
            log("กด Done ในหน้าตั้งเวลา")
            done.first.click()
            time.sleep(2)
            final = p.locator("[role=button] >> visible=true").filter(has_text=re.compile(r"^\s*Schedule( Post)?\s*$")).last
            _wait_for(p, lambda: final.count() > 0, 20, "ปุ่ม Schedule")
            log("กด Schedule")
            final.click()
            _wait_for(p, lambda: not p.get_by_text("Create reel").first.is_visible(), 120, "Facebook ตั้งเวลา")
            time.sleep(4)
            return {"done": "Schedule", "url": p.url}
        _vis(p, '[role=button]:has-text("Schedule for later")').click()
        time.sleep(2)

    final = p.locator("[role=button] >> visible=true").filter(has_text=re.compile(r"^\s*(Post|Schedule|Schedule Post)\s*$")).last
    label = final.inner_text().strip()
    if when and not label.startswith("Schedule"):
        raise RuntimeError("ปุ่มยังเป็น Post ทั้งที่ตั้งเวลาแล้ว — ไม่กดเพื่อกันโพสต์ทันที")
    if shot:
        p.screenshot(path=shot)
    if dry_run:
        log(f"ทดสอบเสร็จ — ไม่ได้กด {label}")
        return {"dry_run": True, "button": label}
    log(f"กด {label}")
    if pressed is not None:
        pressed.append(label)
    final.click()
    _wait_for(p, lambda: not final.is_visible(), 180, "Facebook โพสต์")
    time.sleep(3)
    return {"done": label, "url": p.url}


def _type_caption(p, box, caption, log):
    log("ใส่แคปชัน")
    box.first.click()
    for i, line in enumerate(caption.strip().split("\n")):
        if i:
            p.keyboard.press("Shift+Enter")
        if line:
            p.keyboard.insert_text(line)
    time.sleep(1)


def _ai_label(p, click):
    """State of the "Add AI label" switch (found by its row text; one layout has no aria-label); click=True toggles it."""
    return p.evaluate("""(click) => {
        const t = [...document.querySelectorAll('span,div')].find(e => e.offsetParent && e.childElementCount === 0
            && e.innerText.trim() === 'Add AI label');
        let n = t; while (n && !n.querySelector('input[role=switch],input[type=checkbox]')) n = n.parentElement;
        const sw = n && n.querySelector('input[role=switch],input[type=checkbox]');
        if (!sw) return false;
        if (click) sw.click();
        return sw.checked; }""", click)


def _fill_when(p, when):
    combos = p.locator("input[role=combobox] >> visible=true")
    _wait_for(p, lambda: combos.count() >= 2, 15, "ช่องวันเวลา")
    # the page-wide search box is a combobox too: use the last two (date, time)
    n = combos.count()
    for i, val in ((n - 2, when.strftime("%d %b %Y").lstrip("0")), (n - 1, when.strftime("%H:%M"))):
        combos.nth(i).click()
        p.keyboard.press("Control+A")
        p.keyboard.type(val)
        p.keyboard.press("Enter")
        time.sleep(0.5)
    got = [combos.nth(n - 2).input_value(), combos.nth(n - 1).input_value()]
    if got[1] != when.strftime("%H:%M") or str(when.day) not in got[0]:
        raise RuntimeError(f"ตั้งเวลาไม่ติด: {got}")


def check_cart(caption, tries=3, log=print):
    """Find the newest own Reel whose caption starts like ours and report whether Facebook shows the pinned
    product ("Commission eligible" + product card). The card can appear minutes after posting."""
    first = caption.strip().split("\n")[0][:25]
    p = _tab()
    # /me/reels always opens the main page; profile.php resolves to the profile we're acting as now
    p.goto("https://www.facebook.com/profile.php", wait_until="domcontentloaded")
    time.sleep(3)
    base = p.url.split("#")[0]
    reels = base + "&sk=reels_tab" if "profile.php" in base else base.split("?")[0].rstrip("/") + "/reels/"
    for n in range(tries):
        p.goto(reels, wait_until="domcontentloaded")
        time.sleep(6)
        links = p.evaluate("""() => [...new Set([...document.querySelectorAll('a[href*="/reel/"]')]
            .map(a => a.href.split('?')[0]).filter(h => /reel.[0-9]+/.test(h)))].slice(0, 4)""")
        for url in links:
            p.goto(url, wait_until="domcontentloaded")
            time.sleep(6)
            t = p.evaluate("() => document.body.innerText")
            if first in t:
                ok = "Commission eligible" in t
                if ok or n == tries - 1:
                    return {"url": url, "cart": ok}
                break
        log(f"ยังไม่เห็นตะกร้า รอเช็กใหม่ ({n + 1}/{tries})")
        time.sleep(60)
    return {"url": None, "cart": False}


def comment_link(url, text, page=None, log=print):
    """Comment `text` (the cart link) on our own Reel, as the page. Skips if a comment with the link is already there."""
    if page:
        switch_profile(page, log)
    p = _tab()
    p.goto(url, wait_until="domcontentloaded")
    _ensure_english(p)
    box = None
    for n in range(20):
        time.sleep(1.5)
        cand = p.locator("[role=textbox][aria-label^='Comment as'] >> visible=true")
        if cand.count():
            box = cand.first
            break
        if n in (5, 12):  # the side panel can start collapsed: open it with the reel's comment button
            try:
                p.locator("[role=button][aria-label='Comment'] >> visible=true").first.click(timeout=3000)
            except Exception:
                pass
    if box is None:
        raise RuntimeError("ไม่เจอช่องคอมเมนต์ในหน้ารีล")
    link = re.search(r"https?://\S+", text)
    body = p.evaluate("() => document.body.innerText")
    if link and link.group(0) in body:
        log("มีคอมเมนต์ลิงก์อยู่แล้ว — ข้าม")
        return "exists"
    box.click()
    time.sleep(0.5)
    p.keyboard.type(text, delay=15)
    time.sleep(1.5)
    p.keyboard.press("Enter")
    for _ in range(20):
        time.sleep(1.5)
        left = box.inner_text().strip() if box.count() else ""
        body = p.evaluate("() => document.body.innerText")
        if not left and (not link or link.group(0) in body):
            log("คอมเมนต์ลิงก์ตะกร้าแล้ว ✓")
            return "ok"
    raise RuntimeError("กดส่งคอมเมนต์แล้วแต่ยังไม่เห็นคอมเมนต์ขึ้น — เช็กในเพจ")


def current_profile(p):
    """Name we're acting as, from the home feed composer "What's on your mind, NAME?"."""
    if p.url.rstrip("/") != "https://www.facebook.com":
        p.goto("https://www.facebook.com/", wait_until="domcontentloaded")
    for _ in range(15):
        t = p.evaluate("() => document.body.innerText")
        m = re.search(r"(?:What's on your mind, |คุณกำลังคิดอะไรอยู่\s*)(.+?)\s*\?", t)
        if m:
            return m.group(1).strip()
        time.sleep(1)
    return ""


def switch_profile(name, log=print):
    """Act as the given page/profile (same Facebook login). Pages under another login need their own Chrome profile."""
    p = _tab()
    p.goto("https://www.facebook.com/", wait_until="domcontentloaded")
    time.sleep(4)
    if "login" in p.url:
        raise RuntimeError("Facebook หลุดล็อกอิน — กดปุ่มล็อกอิน Facebook ก่อน")
    _ensure_english(p)
    if current_profile(p) == name:
        return
    log(f"สลับไปเพจ {name}")
    p.get_by_role("button", name="Account, your profile").first.click()
    time.sleep(2)
    target = p.locator("[role=dialog] >> visible=true").get_by_text(name, exact=True)
    if not target.count():
        p.get_by_text("See all profiles", exact=True).first.click()
        time.sleep(3)
        target = p.locator("[role=dialog] >> visible=true").get_by_text(name, exact=True)
    if not target.count():
        p.keyboard.press("Escape")
        raise RuntimeError(f"ไม่เจอเพจ \"{name}\" ในบัญชี Facebook นี้ — ชื่อต้องตรงกับในเมนูสลับโปรไฟล์")
    target.last.click()
    for _ in range(6):
        time.sleep(5)
        try:
            p.goto("https://www.facebook.com/", wait_until="domcontentloaded")
            if current_profile(p) == name:
                log(f"ตอนนี้โพสต์ในนาม {name}")
                return
        except Exception:
            pass
    raise RuntimeError(f"สลับไปเพจ {name} ไม่สำเร็จ")


def _set_cover(p, path, log, names=("Choose cover", "Add thumbnail", "Edit")):
    """Upload our cover image as the Reel thumbnail (Choose cover / Edit → Upload → Save).
    Best effort: a layout without the option just keeps Facebook's own frame.
    Page-style composers call this on the edit screen with names=("Choose cover",): their settings screen has an
    "Edit" breadcrumb that would jump back to the edit screen and lose the Add product option."""
    for name in names:
        btn = p.locator(f"[role=button][aria-label='{name}'] >> visible=true")
        if not btn.count():
            btn = p.get_by_text(name, exact=True)
        if btn.count() and btn.first.is_visible():
            try:
                btn.first.click(timeout=8000)
            except Exception:
                try:  # an overlay (e.g. the cover badge) can sit on top of the tile
                    btn.first.click(timeout=5000, force=True)
                except Exception as e:
                    log(f"กดปุ่มภาพปกไม่ได้ ({str(e)[:60]}) — ใช้ภาพจากคลิปแทน")
                    return
            break
    else:
        log("ไม่เจอปุ่มเปลี่ยนภาพปก — ใช้ภาพจากคลิปแทน")
        return
    dlg = p.locator("[role=dialog]:has(input[type=file]) >> visible=true").last
    try:
        _wait_for(p, lambda: dlg.count() > 0, 15, "หน้าต่างภาพปก")
        log("ใส่ภาพปก")
        dlg.locator("input[type=file]").last.set_input_files(path)
        time.sleep(4)
        dlg.locator('[role=button]:has-text("Save") >> visible=true').last.click()
        time.sleep(2)
    except Exception as e:
        log(f"ใส่ภาพปกไม่ได้ ({str(e)[:80]}) — ใช้ภาพจากคลิปแทน")
        p.keyboard.press("Escape")


PUBLISHED = "https://business.facebook.com/latest/posts/published_posts"


def page_stats(name, log=print, pages=40):
    """Read the Business Suite "Published" table for one page: caption, date, views, viewers, follows,
    interactions per post. Scrolls the table's own container until no new rows come (older posts load
    as it scrolls); before, only the first ~9 rows were read. No export/download."""
    switch_profile(name, log)
    p = _tab(PUBLISHED)
    time.sleep(8)
    for label in ("Dismiss", "Close"):
        try:
            for b in p.get_by_role("button", name=label).all()[:4]:
                if b.is_visible():
                    b.click(timeout=2000)
        except Exception:
            pass
    rows, seen, idle = [], set(), 0
    for _ in range(pages):
        before = len(rows)
        got = p.evaluate(r"""() => {
            const out = [];
            for (const r of document.querySelectorAll('[role=row], tr')) {
                const t = r.innerText.trim();
                if (!t || !/\b(Reel|Text|Photo|Video)\b/.test(t)) continue;
                out.push(t.split('\n').map(s => s.trim()).filter(Boolean));
            }
            return out;
        }""")
        for cells in got:
            key = "|".join(cells[:3])
            if key not in seen:
                seen.add(key)
                rows.append(cells)
        idle = idle + 1 if len(rows) == before else 0
        if idle >= 3:
            break
        # the table scrolls inside its own container: scroll that container (the nearest scrollable parent
        # of the last row) to its end, and wheel over the last row too, so older posts load
        box = p.evaluate(r"""() => {
            const r = [...document.querySelectorAll('[role=row], tr')], last = r[r.length - 1];
            if (!last) { window.scrollTo(0, document.body.scrollHeight); return null; }
            last.scrollIntoView({block: 'end'});
            for (let el = last.parentElement; el && el !== document.body; el = el.parentElement) {
                const s = getComputedStyle(el);
                if (/(auto|scroll)/.test(s.overflowY) && el.scrollHeight > el.clientHeight + 5) { el.scrollTop = el.scrollHeight; break; }
            }
            const b = last.getBoundingClientRect();
            return {x: b.left + b.width / 2, y: Math.max(5, Math.min(b.top + b.height / 2, innerHeight - 5))};
        }""")
        if box:
            p.mouse.move(box["x"], box["y"])
        p.mouse.wheel(0, 3000)
        for t in ("See more", "Load more", "Show more"):
            try:
                b = p.get_by_role("button", name=t)
                if b.count() and b.first.is_visible():
                    b.first.click(timeout=2000)
            except Exception:
                pass
        time.sleep(4)
    log(f"{name}: อ่านสถิติ {len(rows)} โพสต์")
    return rows
