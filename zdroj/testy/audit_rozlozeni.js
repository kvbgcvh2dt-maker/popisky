() => {
  const vis = e => { const r = e.getBoundingClientRect(); const cs = getComputedStyle(e);
    return r.width > 0 && r.height > 0 && cs.visibility !== "hidden" && cs.display !== "none" && e.closest(".page.on, aside, nav, #dlg") ; };
  const popis = e => (e.id ? "#" + e.id : e.tagName.toLowerCase() + (e.className && typeof e.className == "string" ? "." + e.className.trim().split(/\s+/).join(".") : "")) + " «" + (e.innerText || e.value || e.placeholder || "").trim().slice(0, 40) + "»";
  const out = [];
  // 1) přetečení textu (tlačítka, buňky, štítky, popisky polí)
  document.querySelectorAll("button, .btn, td, th, label, .tag, .b, a, select, .pill, h2, h3, .t").forEach(e => {
    if (!vis(e)) return; const cs = getComputedStyle(e);
    if (cs.textOverflow === "ellipsis") return;
    if (e.scrollWidth > e.clientWidth + 2 && cs.overflowX !== "auto" && cs.overflowX !== "scroll" && e.clientWidth > 0)
      out.push("PRETEKA " + popis(e) + ` ${e.scrollWidth}>${e.clientWidth}`);
  });
  // 2) ovládací prvky na stejném řádku s různou výškou / posunutým středem
  const ctl = [...document.querySelectorAll("button.btn, input:not([type=checkbox]):not([type=radio]):not([type=range]):not([type=color]), select")].filter(vis);
  const rodice = new Map();
  ctl.forEach(e => { const p = e.parentElement; if (!rodice.has(p)) rodice.set(p, []); rodice.get(p).push(e); });
  rodice.forEach((sez, p) => {
    if (sez.length < 2) return;
    const radky = [];
    sez.forEach(e => { const r = e.getBoundingClientRect(); let rd = radky.find(x => Math.abs(x.top - r.top) < r.height * 0.6); if (!rd) radky.push(rd = { top: r.top, e: [] }); rd.e.push([e, r]); });
    radky.forEach(rd => { if (rd.e.length < 2) return;
      const vys = rd.e.map(([e, r]) => r.height), stredy = rd.e.map(([e, r]) => r.top + r.height / 2);
      const inp = rd.e.filter(([e]) => e.tagName !== "BUTTON");
      if (Math.max(...stredy) - Math.min(...stredy) > 3) out.push("STRED " + rd.e.map(([e, r]) => popis(e) + "@" + Math.round(r.top + r.height / 2)).join(" | "));
      else if (inp.length && rd.e.length > inp.length && Math.max(...vys) - Math.min(...vys) > 4) out.push("VYSKA " + rd.e.map(([e, r]) => popis(e) + "=" + Math.round(r.height)).join(" | "));
    });
  });
  // 3) prvek vyčnívá z karty
  document.querySelectorAll(".card, .box, .karta, section.card").forEach(k => { if (!vis(k)) return; const kr = k.getBoundingClientRect();
    k.querySelectorAll("button, input, select, textarea, table").forEach(e => { if (!vis(e)) return; const r = e.getBoundingClientRect();
      if (r.right > kr.right + 1 || r.left < kr.left - 1) out.push("VYCNIVA " + popis(e) + ` z ${popis(k).slice(0,40)}`); }); });
  // 4) tabulky: buňky v řádku zarovnané nahoře vs uprostřed nejednotně
  document.querySelectorAll("table").forEach(t => { if (!vis(t)) return;
    const va = new Set([...t.querySelectorAll("tbody td")].slice(0, 60).map(td => getComputedStyle(td).verticalAlign));
    if (va.size > 1) out.push("TABULKA nejednotné svislé zarovnání " + popis(t).slice(0, 50) + " " + [...va].join(","));
  });
  return [...new Set(out)];
}
