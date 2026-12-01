// Live activity panel: what AutoClip is doing right now, the queue, and every step's log line.
// Included by index.html and clips.html; polls /api/activity every 3 s.
(function () {
  const css = `
  #acAct{position:fixed;right:12px;bottom:12px;z-index:9999;width:min(380px,calc(100vw - 24px));
    background:#14161c;color:#e8e8ea;border:1px solid #2c303a;border-radius:12px;font:13px/1.45 system-ui,sans-serif;
    box-shadow:0 8px 28px rgba(0,0,0,.45)}
  #acAct header{display:flex;align-items:center;gap:8px;padding:9px 12px;cursor:pointer;user-select:none;
    position:static;background:transparent;border:0;flex-wrap:nowrap;color:inherit}
  #acAct .dot{width:9px;height:9px;border-radius:50%;background:#5b616e;flex:none}
  #acAct .dot.on{background:#3ecf6a;animation:acp 1.2s infinite}
  #acAct .dot.err{background:#ef5350}
  @keyframes acp{50%{opacity:.35}}
  #acAct .now{flex:1;min-width:0}
  #acAct .now .t{white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
  #acAct .now .s{color:#cfd2da;font-size:12.5px;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
  #acAct .tog{opacity:.6}
  #acAct .body{display:none;border-top:1px solid #2c303a;max-height:46vh;overflow:auto;padding:6px 12px 10px}
  #acAct.open .body{display:block}
  #acAct .q{color:#a9adb8;margin:4px 0 6px}
  #acAct .row{display:flex;gap:8px;padding:2px 0}
  #acAct .row time{color:#7d8290;flex:none;font-variant-numeric:tabular-nums}
  #acAct .row b{color:#ffb74d;font-weight:600;flex:none}
  #acAct .row.err span{color:#ef9a9a}
  #acAct .row.ok span{color:#8fe3a8}
  #acAct .big{opacity:.75;padding:0 4px;font-size:15px;cursor:pointer}
  #acAct .big:hover{opacity:1}
  #acAct.wide{left:12px;right:12px;top:72px;bottom:12px;width:auto;display:flex;flex-direction:column}
  #acAct.wide .body{display:block;max-height:none;flex:1;font-size:14px}
  #acAct.wide .now .s{-webkit-line-clamp:3;font-size:14px}`;
  const st = document.createElement("style"); st.textContent = css; document.head.appendChild(st);
  const box = document.createElement("div"); box.id = "acAct";
  box.innerHTML = `<header><span class="dot"></span><span class="now">กำลังโหลดสถานะ…</span><span class="big" title="ขยายเต็มจอ / ย่อ">⛶</span><span class="tog">▲</span></header>
    <div class="body"><div class="q"></div><div class="log"></div></div>`;
  document.body.appendChild(box);
  const $ = s => box.querySelector(s);
  let open = false; try { open = localStorage.getItem("acActOpen") === "1"; } catch (e) {}
  const setOpen = v => { open = v; box.classList.toggle("open", v); $(".tog").textContent = v ? "▼" : "▲";
    try { localStorage.setItem("acActOpen", v ? "1" : "0"); } catch (e) {} };
  setOpen(open);
  let wide = false; try { wide = localStorage.getItem("acActWide") === "1"; } catch (e) {}
  const setWide = v => { wide = v; box.classList.toggle("wide", v); $(".big").textContent = v ? "🗗" : "⛶";
    try { localStorage.setItem("acActWide", v ? "1" : "0"); } catch (e) {} };
  setWide(wide);
  $(".big").onclick = e => { e.stopPropagation(); setWide(!wide); if (wide) setOpen(true); };
  $("header").onclick = () => wide ? setWide(false) : setOpen(!open);
  document.addEventListener("keydown", e => { if (e.key === "Escape" && wide) setWide(false); });
  const esc = s => String(s).replace(/[&<>]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));
  const hm = t => new Date(t * 1000).toLocaleTimeString("th-TH", {hour: "2-digit", minute: "2-digit", second: "2-digit"});
  const dur = s => s < 60 ? `${s|0} วิ` : `${(s/60)|0} นาที`;
  let feed = [];
  async function tick() {
    try {
      const r = await (await fetch("/api/activity")).json();
      feed = r.feed;
      const dot = $(".dot");
      if (r.running) {
        dot.className = "dot on";
        $(".now").innerHTML = `<div class="t"><b>${esc(r.running.label)}</b>` +
          (r.running.started ? ` <span style="color:#7d8290">· ทำมา ${dur(r.now - r.running.started)}</span>` : "") +
          `</div><div class="s">${esc(r.running.last)}</div>`;
      } else {
        const last = feed[feed.length - 1];
        dot.className = "dot" + (last && /^ผิดพลาด/.test(last.msg) ? " err" : "");
        $(".now").textContent = "ว่าง — ไม่มีงานกำลังทำ" + (last ? ` · ล่าสุด ${last.label}: ${last.msg}` : "");
      }
      $(".q").textContent = r.queued.length ? `รอคิว: ${r.queued.join(", ")}` : "ไม่มีงานรอคิว";
      $(".log").innerHTML = feed.slice(wide ? -300 : -60).reverse().map(e =>
        `<div class="row ${/ผิดพลาด|ไม่สำเร็จ|หลุดอ่าน/.test(e.msg) ? "err" : /เสร็จ ✓/.test(e.msg) ? "ok" : ""}"><time>${hm(e.t)}</time>` +
        `<b>${esc(e.label)}</b><span>${esc(e.msg)}</span></div>`).join("") || `<div class="q">ยังไม่มีบันทึก</div>`;
    } catch (e) {
      $(".dot").className = "dot err"; $(".now").textContent = "ติดต่อเซิร์ฟเวอร์ไม่ได้ — watchdog จะเปิดให้ใหม่";
    }
  }
  tick(); setInterval(tick, 3000);
})();
