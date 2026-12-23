// Every section of the regulations is a page standing in one of three rings, one ring per part.
// Lines between pages are real cross-references. An answer lights the pages it was taken from.
import { calm, ease, HUE, Stage, T } from "./stage.js";

const RING = { "21cfr211": 8.4, "21cfr11": 5, "21cfr210": 2.7 };
const NAME = { "21cfr211": "Part 211", "21cfr11": "Part 11", "21cfr210": "Part 210" };

export function build(host, sections, onPick) {
  const stage = new Stage(host, { fit: [22.5, 15.5], tilt: 0.62, look: [0, 0.6, 0] });
  const pages = new Map(), links = [], hit = [], v = new T.Vector3();

  for (const [doc, r] of Object.entries(RING)) {
    const own = sections.filter((s) => s.doc_id === doc);
    // A gap between subparts, so the ring shows how the part is organised
    const breaks = own.filter((s, i) => i && s.group !== own[i - 1].group).length, slots = own.length + breaks * 0.9 + 1.5;
    let slot = 0;
    own.forEach((s, i) => {
      if (i && s.group !== own[i - 1].group) slot += 0.9;
      const a = -Math.PI / 2 + ((slot++ + 1) / slots) * Math.PI * 2, tall = 0.95 + Math.min(s.passages, 6) * 0.17;
      const wire = stage.wire(HUE.wire, 1.7), page = stage.solid(new T.BoxGeometry(0.56, tall, 0.09), wire, tall / 2 + 0.05);
      page.position.x = Math.cos(a) * r; page.position.z = Math.sin(a) * r; page.rotation.y = Math.PI / 2 - a; stage.scene.add(page);
      const halo = stage.halo(HUE.mark, 2.6, 0); page.add(halo);
      const p = { s, page, wire, halo, hull: page.children[0].material, base: tall / 2 + 0.05, tall, state: "idle", tag: null };
      page.children[0].userData.page = p; hit.push(page.children[0]); pages.set(s.id, p);
    });
    const edge = new T.Mesh(new T.RingGeometry(r + 0.62, r + 0.66, 160), new T.MeshBasicMaterial({ color: HUE.wire, transparent: true, opacity: 0.5, side: T.DoubleSide }));
    edge.rotation.x = -Math.PI / 2; edge.position.y = 0.02; stage.scene.add(edge);
    stage.tag(NAME[doc], () => v.set(0, 0, r + 1.05), "part");
  }

  const top = (p) => p.page.position.clone().setY(p.page.position.y + p.tall / 2);
  for (const s of sections) for (const to of s.cites) {
    const a = top(pages.get(s.id)), b = top(pages.get(to)), mid = a.clone().add(b).multiplyScalar(0.5); mid.y += 0.8 + a.distanceTo(b) * 0.28;
    const curve = new T.QuadraticBezierCurve3(a, mid, b), mat = new T.LineBasicMaterial({ color: HUE.violet, transparent: true, opacity: 0.2, blending: T.AdditiveBlending, depthWrite: false });
    stage.scene.add(new T.Line(new T.BufferGeometry().setFromPoints(curve.getPoints(40)), mat)); links.push({ from: s.id, to, curve, mat, lit: false });
  }

  // The question: a knot of light above the rings
  const core = new T.Group(), coreWire = stage.wire(HUE.amber, 2.4), heart = stage.solid(new T.IcosahedronGeometry(0.62, 0), coreWire), coreHalo = stage.halo(HUE.amber, 4, 0.36);
  core.add(heart, coreHalo); core.position.set(0, 4.9, 0); stage.scene.add(core);

  const LOOK = { idle: [HUE.wire, 0, 0.55, 0], found: [HUE.ice, 0.35, 0.9, 0.12], cited: [HUE.mark, 1.15, 1.5, 0.5], open: [HUE.ice, 0.8, 1.3, 0.35] };
  let busy = false, hover = null, tone = HUE.amber;
  const colour = new T.Color(), warm = new T.Color(0x6a5a16), cold = new T.Color(0x16246a);
  stage.frames.push((t, dt) => {
    for (const p of pages.values()) {
      const [hue, lift, glow, halo] = p === hover && p.state === "idle" ? LOOK.found : LOOK[p.state];
      p.page.position.y = calm ? p.base + lift : ease(p.page.position.y, p.base + lift, dt, 5);
      p.wire.color.lerp(colour.set(hue), 1 - Math.exp(-dt * 7)); p.hull.emissive.lerp(p.state === "cited" ? warm : cold, 1 - Math.exp(-dt * 6));
      p.hull.emissiveIntensity = ease(p.hull.emissiveIntensity, glow, dt, 6); p.halo.material.opacity = ease(p.halo.material.opacity, halo, dt, 5);
    }
    for (const l of links) l.mat.opacity = ease(l.mat.opacity, l.lit ? 1 : 0.2, dt, 5);
    const spin = calm ? 0 : dt * (busy ? 5 : 0.5); heart.rotation.y += spin; heart.rotation.x += spin * 0.6;
    core.position.y = 4.9 + (calm ? 0 : Math.sin(t * 1.3) * 0.12); coreHalo.scale.setScalar(4 + (busy ? Math.sin(t * 12) * 0.9 : 0)); coreWire.color.lerp(colour.set(tone), 1 - Math.exp(-dt * 6)); coreHalo.material.color.copy(coreWire.color);
  });

  const set = (p, state) => { p.state = state; if (p.tag) { stage.untag(p.tag); p.tag = null; } };
  const label = (p, cls) => { p.tag = stage.tag(p.s.section, () => p.page.position.clone().setY(p.page.position.y + p.tall / 2 + 1), cls); };
  const arc = (p, up) => { const a = core.position.clone(), b = top(p), mid = a.clone().add(b).multiplyScalar(0.5); mid.y += 1.4; return up ? new T.QuadraticBezierCurve3(b, mid, a) : new T.QuadraticBezierCurve3(a, mid, b); };
  let run = 0;

  // Reading a page: hover names it, a click opens its text
  const ray = new T.Raycaster(), at = new T.Vector2(), name = stage.tag("", () => (hover && !hover.tag ? hover.page.position.clone().setY(hover.page.position.y + hover.tall / 2 + 1) : null), "found");
  const find = (e) => { const b = host.getBoundingClientRect(); at.set(((e.clientX - b.left) / b.width) * 2 - 1, 1 - ((e.clientY - b.top) / b.height) * 2); ray.setFromCamera(at, stage.camera); return ray.intersectObjects(hit)[0]?.object.userData.page ?? null; };
  host.addEventListener("pointermove", (e) => { hover = find(e); host.style.cursor = hover ? "pointer" : ""; if (hover) name.el.textContent = `${hover.s.section} ${hover.s.heading}`; });
  host.addEventListener("pointerleave", () => (hover = null));
  host.addEventListener("click", (e) => { const p = find(e); if (p) onPick(p.s.doc_id, p.s.id); });

  return {
    ask() { run++; busy = true; tone = HUE.amber; pages.forEach((p) => set(p, "idle")); links.forEach((l) => (l.lit = false)); },
    async answer(a) {
      const mine = ++run; busy = false;
      const cited = new Set(a.citations.map((c) => c.section.replace("§ ", "")));
      const found = [...new Set([...a.retrieved.map((r) => r.chunk.sec_id), ...cited])].map((id) => pages.get(id)).filter(Boolean);
      await Promise.all(found.map((p, i) => stage.send(arc(p), HUE.ice, 0.7, i * 0.08).then(() => mine === run && set(p, "found"))));
      if (mine !== run) return;
      if (a.abstained) { tone = HUE.red; stage.ripple(HUE.red); return; }
      stage.ripple(HUE.mark);
      for (const p of found) if (cited.has(p.s.id)) { set(p, "cited"); label(p, "cited"); stage.send(arc(p, true), HUE.mark, 0.9, 0.3); }
      for (const l of links) if (pages.get(l.from).state !== "idle" && pages.get(l.to).state !== "idle" && (cited.has(l.from) || cited.has(l.to))) { l.lit = true; stage.send(l.curve, HUE.violet, 1.2, 0.5); }
    },
    fail() { run++; busy = false; tone = HUE.red; },
    point(id) { hover = id ? pages.get(id) ?? null : null; },
    open(id) { pages.forEach((p) => { if (p.state === "open") set(p, "idle"); }); const p = pages.get(id); if (p && p.state !== "cited") { set(p, "open"); label(p, "found"); } links.forEach((l) => { if (l.from === id || l.to === id) { l.lit = true; stage.send(l.curve, HUE.violet, 1); } }); },
  };
}
