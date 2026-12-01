# Short drama (ละครสั้น) episodes, 1-2 min, built on the AutoClip pieces: meta.ai writes the episode in a fixed
# format (structure borrowed from zenstory-ai/drama-skills: hook in 3 s → conflict → twist → cliffhanger,
# locked character looks, one shot per line), every shot is a meta.ai video in which the character SPEAKS
# the Thai line (face from the model library photo), then shots play in order with subtitles, an opening
# headline, a "next episode" end card and a cover.
import json, os, re, subprocess, time

import library, meta, pipeline

# Genres: how the story is told (beats, tropes) + the film look + how people talk. Picked once per series.
GENRES = {
    "thai": {"label": "ละครไทยยุคปัจจุบัน",
             "style": "cinematic Thai drama, realistic, natural lighting, warm film colour grade",
             "speech": "ภาษาพูดธรรมชาติแบบละครไทย",
             "rules": "เรื่องชีวิตคนไทยปัจจุบัน ความสัมพันธ์ ครอบครัว ที่ทำงาน ตัวละครมีเหตุผลของตัวเอง"},
    "thai_soap": {"label": "ละครน้ำเน่าไทย (ตบจูบ ชิงรัก หักสวาท)",
                  "style": "Thai prime-time soap opera, glossy cinematic lighting, rich mansion interiors and luxury cars, "
                           "dramatic close-ups, saturated colours, realistic live-action",
                  "speech": "สำนวนละครหลังข่าวไทย พูดเชือดเฉือน ประชดประชัน มีประโยคเด็ดให้จำ เช่น \"เธอมันก็แค่…\" แต่ไม่หยาบคาย",
                  "rules": "ขนบละครหลังข่าวไทย: รักสามเส้า นางร้ายแย่งพระเอก แม่ผัวกับลูกสะใภ้ รวยกับจน ความลับชาติกำเนิด "
                           "พินัยกรรม/มรดก การเข้าใจผิดที่คนดูรู้แต่ตัวละครไม่รู้ ทุกตอนต้องมีฉากเผชิญหน้าที่ปะทะคารมแรง "
                           "และมีฉากน้ำตาหรือฉากที่ทำให้คนดูกรี๊ด ห้ามมีการทำร้ายร่างกายจริงจัง (ตบได้แค่ท่าทางขู่ ไม่โดนจริง)"},
    "korean": {"label": "ซีรีส์เกาหลี (โรแมนติก/แชโบล)",
               "style": "Korean drama look, soft cinematic lighting, shallow depth of field, clean pastel colour grade, "
                        "Seoul city, modern cafe or rooftop, realistic live-action",
               "speech": "สำนวนซีรีส์เกาหลีพากย์ไทย นุ่มนวล อบอุ่น มีประโยคซึ้งๆ ให้จำ เรียกกันว่า คุณ/นาย/เธอ",
               "rules": "ขนบซีรีส์เกาหลี: ทายาทแชโบลเย็นชากับนางเอกธรรมดาที่ไม่ยอมใคร สัญญาแต่งงาน/แฟนปลอม รักแรกที่กลับมา "
                        "ความลับในอดีต ความรักค่อยๆ ก่อตัว (slow burn) มีจังหวะหยุดมองตากันในช็อตสำคัญ ฝนตก ร่มคันเดียว "
                        "ทุกตอนจบด้วยฉากที่ทำให้ใจเต้นหรือการเปิดเผยความลับ"},
    "wuxia": {"label": "ซีรีส์จีนกำลังภายใน",
              "style": "ancient Chinese wuxia drama, cinematic, misty mountains, lanterns, flowing robes in the wind, "
                       "dramatic martial arts movie lighting, realistic live-action",
              "speech": "สำนวนซีรีส์จีนกำลังภายในพากย์ไทย ใช้ ข้า เจ้า ท่าน ประโยคสั้น ทรงพลัง",
              "rules": "ขนบนิยายจีนกำลังภายใน: สำนัก ความแค้น คัมภีร์ ศิษย์พี่ศิษย์น้อง ความภักดีและการทรยศ"},
    "thai_horror": {"label": "ผี/สยองขวัญไทย",
                    "style": "Thai horror drama, dark moody lighting, old Thai house at night, cinematic, realistic",
                    "speech": "ภาษาพูดธรรมชาติแบบละครไทย",
                    "rules": "ความเชื่อไทย บ้านเก่า ของเฮี้ยน ค่อยๆ เพิ่มความหลอน ไม่มีภาพสยดสยองโจ่งแจ้ง"},
}

# Camera grammar: every shot names one framing; the shot prompt turns it into plain English for meta.ai.
CAMS = {
    "CU": "close-up on the speaker's face",
    "ECU": "extreme close-up, eyes and mouth, slow push-in",
    "MCU": "medium close-up, chest up",
    "OTS": "over the listener's shoulder onto the speaker's face",
    "TWO": "two-shot, speaker facing camera",
    "WIDE": "wide shot of the place, speaker mid-ground facing camera",
}
FACE_RULE = "Speaker's face clear, lit, turned to camera, lips moving with the words, film look"

DRAMA_PROMPT = """เขียนละครสั้นแนวตั้ง 1 ตอน ภาษาไทย สำหรับ Facebook Reels / TikTok ยาวประมาณ {seconds} วินาที
ให้อารมณ์เหมือนดูหนัง/ซีรีส์จริง
แนว/พล็อต: {premise}
ขนบของแนวนี้: {rules}
ตัวละคร (ใช้แค่นี้ ห้ามเพิ่มตัวละครที่พูดได้):
{cast}
โครงเรื่อง (ตอนยาวพอให้คนดูรู้เรื่องและอิน):
- ช่วงเปิด (2 ช็อตแรก): hook ที่ทำให้หยุดเลื่อนภายใน 3 วินาที แล้วบอกให้รู้ว่าใครเป็นใคร ต้องการอะไร
- ช่วงกลาง: ความขัดแย้งค่อยๆ แรงขึ้น มีเหตุผลของแต่ละฝ่าย มีอารมณ์ (โกรธ เจ็บ สงสัย) อย่างน้อย 1 ฉากปะทะ
- จุดพลิกช่วงท้าย แล้วช็อตสุดท้ายจบแบบค้างให้อยากดูตอนต่อไป
- ทั้งหมด {shots} ช็อต ช็อตละ 1 ตัวละครพูด 1-2 ประโยคต่อเนื่อง ยาว 50-90 ตัวอักษร (พูดจบใน 8 วินาที)
- ส่วนใหญ่ให้เป็นช็อตคนเดียว (โคลสอัพ/มีเดียมคนพูด) มีสองคนในเฟรมได้ไม่เกิน 4 ช็อต
- มุมกล้องแบบหนัง เลือก 1 แบบต่อช็อต: CU (โคลสอัพหน้า) ECU (โคลสอัพตา/ปาก) MCU (ครึ่งตัว) OTS (ข้ามไหล่คนฟัง เห็นหน้าคนพูด) TWO (สองคนในเฟรม) WIDE (มุมกว้างเห็นสถานที่)
  · คนพูดต้องเห็นหน้าชัดทุกช็อต หันหน้าเข้ากล้อง ห้ามหันหลัง ห้ามอยู่ไกลจนเห็นปากไม่ชัด
  · ช็อตแรกของแต่ละสถานที่ใช้ WIDE หรือ MCU ให้คนดูรู้ว่าอยู่ที่ไหน
  · ฉากปะทะ/สนทนาสลับ OTS กับ CU ระหว่างสองฝ่าย
  · จุดสำคัญ (hook, จุดพลิก, ประโยคเด็ด, ช็อตจบค้าง) ใช้ ECU หรือ CU ทุกครั้ง
- ระบุจังหวะของแต่ละช็อต: HOOK / SETUP / CONFLICT / TWIST / CLIFF
- ใช้สถานที่ไม่เกิน 2 แห่งต่อตอน กำหนดไว้ใน LOCATIONS แล้วทุกช็อตอ้างรหัสสถานที่ ช่วงเวลา/แสงเหมือนกันทั้งตอน
- {speech} เขียนตัวเลขเป็นคำอ่าน ไม่มีคำหยาบ ไม่มีเนื้อหาทางเพศหรือความรุนแรงรุนแรง
- ห้ามอ้างอิงละคร/ตัวละคร/แบรนด์ที่มีอยู่จริง
ตอบตามรูปแบบนี้เท่านั้น:
TITLE_START
(ชื่อตอนสั้นๆ)
TITLE_END
HOOK_START
(พาดหัวบนภาพปก 1 บรรทัด รูปแบบ: เกริ่นสั้น | ประโยคหลักครอบคำเด็ด 1 คำด้วย [ ] | ประโยคตอบ)
HOOK_END
LOCATIONS_START
(สถานที่บรรทัดละแห่ง รูปแบบ: รหัส || English description: place, architecture, props, weather, time of day, lighting, colour palette
 ตัวอย่าง: L1 || wooden bridge over a misty gorge, red paper lanterns on the rails, full moon at night, cold blue light)
LOCATIONS_END
SHOTS_START
(ช็อตละบรรทัด รูปแบบ: รหัสคนพูด || ประโยคที่พูด (ไทย) || รหัสทุกคนที่เห็นในเฟรม คั่นด้วย , || รหัสสถานที่ || มุมกล้อง || จังหวะ || English: action, emotion, where they stand in the place
 ตัวอย่าง: B || แต่งตัวแบบนี้มาทำงานเหรอ || B || L1 || CU || HOOK || arrogant smirk, arms crossed, standing at the left rail)
SHOTS_END
SUMMARY_START
(สรุปเหตุการณ์ในตอนนี้ 3-4 ประโยค และปมที่ค้างไว้ สำหรับเขียนตอนต่อไป)
SUMMARY_END
CAPTION_START
(แคปชันโพสต์ 1-2 บรรทัด ชวนคอมเมนต์ + แฮชแท็ก 3-5 อัน)
CAPTION_END"""


CAST_PROMPT = """ออกแบบตัวละครหลักสำหรับละครสั้นแนวตั้ง ภาษาไทย
ชื่อเรื่อง: {title}
แนวเรื่อง: {genre}
ขนบของแนวนี้: {rules}
โลก/เรื่องหลัก: {world}
ตัวละครที่ผู้ใช้กำหนดไว้แล้ว (ต้องใช้ตามนี้ ชื่อและรหัสห้ามเปลี่ยน แค่ใส่หน้าตาให้):
{given}
- รวมแล้วมีตัวละครที่พูดได้ {n} ตัว ถ้ายังไม่ครบให้เพิ่มตัวที่ทำให้เรื่องมีความขัดแย้ง (เช่น พระเอก นางเอก ตัวร้าย)
- ชื่อเข้ากับแนวเรื่อง หน้าตาแต่ละตัวต่างกันชัดเจน (อายุ ทรงผม การแต่งตัว) จำได้ทันทีในช็อตโคลสอัพ
- ห้ามใช้ชื่อหรือหน้าตาของดาราหรือคนจริง
ตอบตามรูปแบบนี้เท่านั้น:
WORLD_START
(ถ้าโลก/เรื่องหลักข้างบนว่าง: เขียนโลก ความขัดแย้งหลัก และเป้าหมายตัวเอก 3-4 ประโยค ถ้าไม่ว่างให้ตอบ -)
WORLD_END
CAST_START
(ตัวละครละบรรทัด รูปแบบ: รหัส || ชื่อ || บทบาท/นิสัย (ไทย สั้นๆ) || English look: nationality, age, face, hair, outfit kept the same in every episode
 ตัวอย่าง: A || แพรวา || นางเอก ลูกคนใช้ ใจสู้ ไม่ยอมคน || Thai woman, 24, oval face, long straight black hair, simple white blouse and navy skirt)
CAST_END"""


def build_cast(sr, log=print, n=3):
    """Fill in a series' cast with meta.ai: invent characters when none were given, and give every character
    without a model a look; each becomes a drama model (its face is made from the look at the first shot)."""
    g = GENRES.get(sr.get("genre")) or GENRES["thai"]
    given = [c for c in sr.get("cast") or [] if c.get("name")]
    p = meta.page()
    meta.new_chat(p)
    chats = meta._chat_links(p)
    lines = "\n".join(f"- {c['code']}: {c['name']} — {c.get('role') or '-'}" for c in given) or "- (ยังไม่มี ออกแบบใหม่ทั้งหมด)"
    meta.send(p, CAST_PROMPT.format(title=sr["title"], genre=g["label"], rules=g["rules"], world=sr.get("world") or "-",
                                    given=lines, n=max(n, len(given))))
    txt = meta._wait_stable(p, lambda t: t.count("CAST_END") >= 2, before=chats, timeout=240)
    world = meta._block(txt, "WORLD").strip()
    if not (sr.get("world") or "").strip() and world and world not in ("-", "(-)"):
        sr["world"] = world
    by = {c["code"]: c for c in given}
    out = []
    for l in meta._block(txt, "CAST").splitlines():
        parts = [x.strip(" -•*\"") for x in l.split("||")]
        if len(parts) < 4 or not re.fullmatch(r"[A-Z]", parts[0]):
            continue
        c = dict(by.get(parts[0]) or {"code": parts[0], "name": parts[1], "role": parts[2]})
        look = re.sub(r"(?i)^english look:\s*", "", parts[3])
        if not c.get("model_id"):
            c["model_id"] = library.save("model", {"name": f"{c['name']} ({sr['title'][:20]})", "look": look,
                                                    "face": 1, "kind": "drama"})
            log(f"สร้างตัวละคร {c['name']}: {look[:70]}")
        out.append(c)
    out += [c for c in given if c["code"] not in {x["code"] for x in out} and c.get("model_id")]
    if not out:
        raise RuntimeError("meta.ai ออกแบบตัวละครไม่สำเร็จ — ลองใหม่")
    sr["cast"] = out
    save_series(sr)
    return sr


def write_episode(premise, cast, shots=16, seconds=150, log=print, speech="ภาษาพูดธรรมชาติแบบละครไทย", genre=""):
    """cast: [{code, name, role}] → {title, hook, locations:{code: desc}, shots:[{who, line, in, loc, cam, beat, action}]}."""
    p = meta.page()
    meta.new_chat(p)
    chats = meta._chat_links(p)
    roster = "\n".join(f"- {c['code']}: {c['name']} — {c['role']}" for c in cast)
    rules = (GENRES.get(genre) or GENRES["thai"])["rules"]
    meta.send(p, DRAMA_PROMPT.format(premise=premise, cast=roster, shots=shots, seconds=seconds, speech=speech,
                                     rules=rules))
    txt = meta._wait_stable(p, lambda t: t.count("CAPTION_END") >= 2, before=chats, timeout=300)
    codes = {c["code"] for c in cast}
    locs = {}
    for l in meta._block(txt, "LOCATIONS").splitlines():
        parts = [x.strip(" -•*\"") for x in l.split("||")]
        if len(parts) >= 2 and re.fullmatch(r"L\d+", parts[0]):
            locs[parts[0]] = parts[1]
    out = {"title": meta._block(txt, "TITLE"), "hook": meta._block(txt, "HOOK").splitlines()[0].strip(),
           "caption": meta._block(txt, "CAPTION"), "summary": meta._block(txt, "SUMMARY"), "locations": locs,
           "shots": []}
    for l in meta._block(txt, "SHOTS").splitlines():
        parts = [x.strip(" -•*\"") for x in l.split("||")]
        if len(parts) >= 4 and parts[0] in codes and parts[1]:
            inf = [c.strip() for c in parts[2].split(",") if c.strip() in codes] or [parts[0]]
            loc = parts[3] if len(parts) >= 5 and parts[3] in locs else (next(iter(locs), "") if locs else "")
            cam = next((x.upper() for x in parts[4:-1] if x.upper() in CAMS), "")
            beat = next((x.upper() for x in parts[4:-1] if x.upper() in ("HOOK", "SETUP", "CONFLICT", "TWIST", "CLIFF")), "")
            act = re.sub(r"(?i)^english( description of the shot)?:\s*", "", parts[-1])
            if not cam:  # older format or a missing framing: key beats get a close-up, the rest a medium close-up
                cam = "CU" if beat in ("HOOK", "TWIST", "CLIFF") else ("TWO" if len(inf) > 1 else "MCU")
            out["shots"].append({"who": parts[0], "line": parts[1], "in": inf, "loc": loc, "cam": cam, "beat": beat,
                                 "action": act})
    if len(out["shots"]) < 3:
        raise RuntimeError("อ่านบทละครจากคำตอบของ meta.ai ไม่ได้ — ลองใหม่")
    return out


def _still(video, out, t=2.0):
    subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-ss", f"{t}", "-i", video, "-frames:v", "1", "-q:v", "2", out],
                   check=True)
    return out


def ensure_ref(model, d, log=print):
    """Reference photo for face locking. meta.ai refuses to restage any realistic face into a studio portrait
    (even one it generated), so: a generated character's face still is already front-facing on a plain
    background; a real photo is used as it is (best results come from a front-facing, plain-background photo)."""
    ref = os.path.join(library.PHOTOS, f"{model['id']}_ref.jpg")
    if os.path.exists(ref):
        return ref
    return ensure_face(model, d, log)


def ensure_face(model, d, log=print):
    """A character with no photo gets one: meta.ai makes a short clip of them facing the camera, we keep a frame,
    and every later shot attaches that frame so the face stays the same."""
    if library.photo_path(model):
        return library.photo_path(model)
    log(f"สร้างหน้าตัวละคร {model['name']}")
    os.makedirs(os.path.join(d, "faces"), exist_ok=True)
    got = meta.gen_video(f"Vertical 9:16 realistic portrait video: {model['look']}, standing still facing the camera, "
                         "neutral soft daylight, plain background, calm expression, no text", os.path.join(d, "faces"))
    still = _still(got[0]["file"], os.path.join(d, "faces", f"face_{model['id']}.jpg"))
    library.set_photo(model["id"], open(still, "rb").read(), ".jpg")
    import shutil  # already a clean front-facing portrait: it is the reference too
    shutil.copyfile(still, os.path.join(library.PHOTOS, f"{model['id']}_ref.jpg"))
    return library.photo_path(library.get("model", model["id"]))


STYLE = "cinematic Thai short drama look, realistic, natural lighting"


def produce(d, ep, cast, log=print, style=STYLE):
    """All shots in one go (see step() for the queue-friendly version)."""
    faces = {c["code"]: ensure_ref(library.get("model", c["model_id"]), d, log) for c in cast}
    return [make_shot(d, ep, k, cast, faces, log, style) for k in range(len(ep["shots"]))]


def _short(text, n):
    """Cut at the last comma/space before n characters."""
    text = " ".join((text or "").split())
    if len(text) <= n:
        return text
    cut = text[:n]
    return cut[:max(cut.rfind(","), cut.rfind(" "), n // 2)].rstrip(" ,")


def make_shot(d, ep, k, cast, faces, log=print, style=STYLE):
    """One meta.ai shot: every character in frame gets its reference photo attached (speaker first)."""
    os.makedirs(os.path.join(d, "clips"), exist_ok=True)
    by = {c["code"]: c for c in cast}
    s = ep["shots"][k]
    c = by[s["who"]]
    m = library.get("model", c["model_id"])
    log(f"ช็อต {k + 1}/{len(ep['shots'])}: {c['name']}")
    inf = [x for x in (s.get("in") or [s["who"]]) if x in by]
    inf = [s["who"]] + [x for x in inf if x != s["who"]]  # speaker's photo first
    who = "; ".join(f"photo {n + 1} = {by[x]['name']}, "
                    f"{_short(library.get('model', by[x]['model_id'])['look'], 130 if len(inf) == 1 else 95)}"
                    for n, x in enumerate(inf))
    only = "" if len(inf) > 1 else " Only this one person in frame."
    photos = [faces[x] for x in inf]
    place = ""
    loc = s.get("loc") or ""
    if loc and (ep.get("locations") or {}).get(loc):
        place = f" Place: {_short(ep['locations'][loc], 150 if len(inf) == 1 else 100)}."
        ref = os.path.join(d, "locs", f"{loc}.jpg")
        if os.path.exists(ref):  # later shots at the same place: show it the place we already filmed
            photos.append(ref)
            place += f" Photo {len(photos)} = this place: same setting and light, not its people."
    # meta.ai answers "Something went wrong" to long prompts (~1000+ chars): keep every part short
    cam = CAMS.get(s.get("cam") or "", "")
    prompt = (f"Vertical 9:16 {_short(style, 110)}.{place} Camera: {cam or 'medium close-up'}. "
              f"{_short(s['action'], 110)}.{only} {who}. {FACE_RULE}. "
              "Same faces and hair as the character photos, not their backgrounds. "
              f"{c['name']} speaks Thai only, no subtitles, and says exactly: \"{s['line']}\"")
    for attempt in range(3):  # meta.ai sometimes answers "Something went wrong": a fresh chat usually works
        try:
            got = meta.gen_video(prompt, os.path.join(d, "clips"), "Animate: ", photos)
            break
        except RuntimeError as e:
            if "Something went wrong" not in str(e) or attempt == 2:
                raise
            log(f"meta.ai ขัดข้อง ลองใหม่ ({attempt + 1}/2)")
            time.sleep(20)
    s["clip"] = os.path.basename(got[0]["file"])
    if loc and not os.path.exists(os.path.join(d, "locs", f"{loc}.jpg")):
        os.makedirs(os.path.join(d, "locs"), exist_ok=True)
        _still(got[0]["file"], os.path.join(d, "locs", f"{loc}.jpg"), 0.5)
    return got[0]["file"]


def render(d, ep, clips, log=print):
    groups = [[f"{s['line']} || {s['line']}"] for s in ep["shots"]]
    sub = {"position": "bottom", "size": 62, "box": True, "font": "Kanit Bold", "color": "&H00FFFFFF"}
    out, notes = pipeline.render_meta(d, clips, groups, ep["hook"], "keyword", True, True, sub, log,
                                      labels_on=False, cta_text=("ติดตามตอนต่อไป", ep.get("title") or ""))
    return out, notes


def run(job_dir, premise, cast, shots=6, seconds=60, log=print, style=None, speech=None):
    """Whole episode: script → faces → shots → edit → cover. Saves episode.json next to the clips.
    style: visual look for every shot (English); speech: how the dialogue should sound (Thai), e.g. wuxia dubbing."""
    import cover
    ep_path = os.path.join(job_dir, "episode.json")
    if os.path.exists(ep_path):
        ep = json.load(open(ep_path, encoding="utf-8"))
    else:
        log("meta.ai เขียนบทละคร")
        ep = write_episode(premise, cast, shots, seconds, log, speech or "ภาษาพูดธรรมชาติแบบละครไทย")
        ep.update(premise=premise, cast=cast, style=style)
        json.dump(ep, open(ep_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    if all(s.get("clip") and os.path.exists(os.path.join(job_dir, "clips", s["clip"])) for s in ep["shots"]):
        clips = [os.path.join(job_dir, "clips", s["clip"]) for s in ep["shots"]]
    else:
        clips = produce(job_dir, ep, cast, log, **({"style": ep["style"]} if ep.get("style") else {}))
        json.dump(ep, open(ep_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    log("ตัดต่อ + ซับ")
    out, notes = render(job_dir, ep, clips, log)
    ep["notes"] = notes
    try:
        cover.make(os.path.join(job_dir, "cover.jpg"), cover.frame_for(job_dir, 1.5), ep["hook"])
        ep["cover"] = "cover.jpg"
    except Exception as e:
        ep["notes"].append(f"ทำภาพปกไม่ได้: {e}")
    json.dump(ep, open(ep_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    return {"video": out, "episode": ep}


# ---------- series: same cast across episodes, ~2 min each, built one step per worker turn ----------
SERIES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "series")
JOBS = os.path.join(os.path.dirname(os.path.abspath(__file__)), "jobs")


def _sid(title):
    return time.strftime("%Y%m%d-%H%M%S")


def series_path(sid):
    if not re.fullmatch(r"[\w-]+", sid or ""):
        raise ValueError("series id")
    return os.path.join(SERIES_DIR, sid + ".json")


def load_series(sid):
    return json.load(open(series_path(sid), encoding="utf-8"))


def save_series(sr):
    os.makedirs(SERIES_DIR, exist_ok=True)
    json.dump(sr, open(series_path(sr["id"]), "w", encoding="utf-8"), ensure_ascii=False, indent=1)


def list_series():
    if not os.path.isdir(SERIES_DIR):
        return []
    out = []
    for f in sorted(os.listdir(SERIES_DIR), reverse=True):
        if f.endswith(".json"):
            try:
                out.append(json.load(open(os.path.join(SERIES_DIR, f), encoding="utf-8")))
            except Exception:
                pass
    return out


def new_series(title, world, cast, style="", speech="", shots=16, seconds=150, genre=""):
    """cast: [{code, name, role, model_id}] — the same characters (and face photos) in every episode.
    genre: GENRES key; its look and dialogue style fill in style/speech when those are left empty."""
    if not title.strip():
        raise ValueError("ใส่ชื่อเรื่องก่อน")
    # no cast, or rows without a face from the library: build_cast() designs them at the first episode
    g = GENRES.get(genre) or {}
    sr = {"id": _sid(title), "title": title.strip(), "world": world.strip(), "cast": cast, "genre": genre or "thai",
          "style": style.strip() or g.get("style") or STYLE,
          "speech": speech.strip() or g.get("speech") or "ภาษาพูดธรรมชาติแบบละครไทย",
          "shots": int(shots or 16), "seconds": int(seconds or 150), "episodes": [], "created": time.time()}
    save_series(sr)
    return sr


def add_episode(sid, idea=""):
    """Register episode N+1 and return its job id; the server queues task kind 'drama' with {series, n}."""
    sr = load_series(sid)
    n = len(sr["episodes"]) + 1
    job = f"drama-{sid}-ep{n:02d}"
    sr["episodes"].append({"n": n, "job": job, "idea": idea.strip(), "status": "รอคิว"})
    save_series(sr)
    return job, n


def _premise(sr, n, idea):
    done = [e for e in sr["episodes"] if e["n"] < n and e.get("summary")]
    story = "\n".join(f"ตอนที่ {e['n']} {e.get('title', '')}: {e['summary']}" for e in done)
    return (f"ซีรีส์ \"{sr['title']}\" ตอนที่ {n}\nโลก/แนวเรื่อง: {sr['world']}\n"
            + (f"เรื่องที่ผ่านมา:\n{story}\n" if story else "นี่คือตอนแรก ปูตัวละครและความขัดแย้งหลัก\n")
            + (f"ตอนนี้ให้เกิด: {idea}" if idea else "ให้เดินเรื่องต่อจากปมที่ค้างไว้ และจบค้างไปตอนต่อไป"))


def _guess_genre(style):
    """Series made before genres existed: tell the genre from its look."""
    st = style.lower()
    return ("wuxia" if "wuxia" in st else "korean" if "korean" in st else "thai_horror" if "horror" in st
            else "thai_soap" if "soap" in st else "thai")


def step(job_dir, a, log=print):
    """Do ONE unit of an episode (script / one face / one shot / final edit) and return {'_next': True, ...}
    until the last unit, which returns the finished result. State lives in episode.json, so a restart resumes."""
    import cover
    sr = load_series(a["series"]) if a.get("series") else None
    if sr and (not sr.get("cast") or any(not c.get("model_id") for c in sr["cast"])):
        log("meta.ai ออกแบบตัวละคร")
        build_cast(sr, log)
        return {"_next": True, "stage": "cast"}
    n = int(a.get("n") or 1)
    cast = sr["cast"] if sr else a["cast"]
    style = (sr or {}).get("style") or a.get("style") or STYLE
    ep_path = os.path.join(job_dir, "episode.json")

    def mark(**kv):
        if sr:
            s2 = load_series(sr["id"])
            for e in s2["episodes"]:
                if e["n"] == n:
                    e.update(kv)
            save_series(s2)

    if not os.path.exists(ep_path):
        log("meta.ai เขียนบทละคร")
        mark(status="เขียนบท")
        premise = _premise(sr, n, a.get("idea") or next((e.get("idea", "") for e in sr["episodes"] if e["n"] == n), "")) \
            if sr else a["premise"]
        ep = write_episode(premise, cast, int((sr or a).get("shots") or 6), int((sr or a).get("seconds") or 60), log,
                           (sr or {}).get("speech") or a.get("speech") or "ภาษาพูดธรรมชาติแบบละครไทย",
                           (sr or {}).get("genre") or a.get("genre") or _guess_genre((sr or a).get("style") or ""))
        ep.update(premise=premise, cast=cast, style=style, series=(sr or {}).get("id"), n=n)
        json.dump(ep, open(ep_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
        mark(title=ep["title"], status="ทำหน้าตัวละคร")
        return {"_next": True, "stage": "script"}
    ep = json.load(open(ep_path, encoding="utf-8"))
    for c in cast:  # characters without a face photo get one, one per turn
        m = library.get("model", c["model_id"])
        if not library.photo_path(m):
            ensure_face(m, job_dir, log)
            return {"_next": True, "stage": "face"}
    faces = {c["code"]: ensure_ref(library.get("model", c["model_id"]), job_dir, log) for c in cast}
    for k, s in enumerate(ep["shots"]):  # one shot per turn
        if not (s.get("clip") and os.path.exists(os.path.join(job_dir, "clips", s["clip"]))):
            mark(status=f"ช็อต {k + 1}/{len(ep['shots'])}")
            make_shot(job_dir, ep, k, cast, faces, log, style)
            json.dump(ep, open(ep_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
            return {"_next": True, "stage": f"shot {k + 1}/{len(ep['shots'])}"}
    log("ตัดต่อ + ซับ")
    mark(status="ตัดต่อ")
    clips = [os.path.join(job_dir, "clips", s["clip"]) for s in ep["shots"]]
    out, notes = render(job_dir, ep, clips, log)
    ep["notes"] = notes
    try:
        cover.make(os.path.join(job_dir, "cover.jpg"), cover.frame_for(job_dir, 1.5), ep["hook"])
        ep["cover"] = "cover.jpg"
    except Exception as e:
        ep["notes"].append(f"ทำภาพปกไม่ได้: {e}")
    json.dump(ep, open(ep_path, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    mark(status="เสร็จ", title=ep["title"], summary=ep.get("summary", ""), video="final.mp4",
         cover=ep.get("cover"), duration=round(pipeline.duration(out), 1))
    return {"video": out, "episode": ep}
