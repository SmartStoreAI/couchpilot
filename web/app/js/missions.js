// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- missions: the covers one swipes through ----
const ART = {
  party: "Movie Night",
  captions: "Babel Captions",
  lineup: "Autopilot",
  gallery: "Peanut Gallery",
  night: "Neighbor Mode",
};
const HOUR = h => `${h % 12 || 12} ${h < 12 ? "AM" : "PM"}`,
  LANGUAGES = [
    "English",
    "Vietnamese",
    "Spanish",
    "French",
    "German",
    "Portuguese",
    "Japanese",
    "Korean",
    "Chinese",
    "Hindi",
    "Arabic",
    "Italian",
  ];
const mine = new Intl.DisplayNames(["en"], { type: "language" }).of(
  (navigator.language || "en").slice(0, 2),
);
let news = {},
  mission = "",
  party = null,
  heard = null,
  tongue = localStorage.tongue || (LANGUAGES.includes(mine) ? mine : "English");
const running = n =>
  n === "night"
    ? news.night?.on
    : n === "lineup"
      ? news.lineup?.on
      : n === "gallery"
        ? news.gallery?.on
        : news[n];
const command = (name, body) =>
  api("/api/mission", { name, ...body }).then(poll1, e => say(e.message));
const poll1 = async () => {
  try {
    const r = await api("/api/state");
    if (r.missions) missionNews(r.missions, true);
  } catch {}
};
function missionNews(m, now_) {
  const was = JSON.stringify(news);
  news = m;
  lineNews(m.lineup);
  $("go").classList.toggle(
    "live",
    Object.keys(ART).some(n => n !== "lineup" && running(n)),
  );
  const q = m.gallery.quips.at(-1);
  if (q && heard !== null && q.at > heard) quip(q.text);
  heard = q ? q.at : (heard ?? 0);
  if (!$("missions").hidden && (now_ || was !== JSON.stringify(m))) {
    dress();
    panel();
  }
}
let quipOff;
function quip(t) {
  $("quip").hidden = false;
  $("quip").lastElementChild.textContent = t;
  clearTimeout(quipOff);
  quipOff = setTimeout(() => ($("quip").hidden = true), 9000);
}
$("quip").onclick = () => ($("quip").hidden = true);
// Each cover sits in a narrow slot of a real scroller. Where its slot is on the way through decides how far it leans.
const IDS = Object.keys(ART),
  rail_ = $("covers");
let turning = 0,
  dressed = "";
function lean() {
  turning = 0;
  const mid = rail_.scrollLeft + rail_.clientWidth / 2;
  let best = 0,
    least = 1e9;
  [...rail_.children].forEach((slot, i) => {
    const o = (slot.offsetLeft + 62 - mid) / 124,
      a = Math.abs(o),
      n = Math.min(a, 1),
      e = n * n * (3 - 2 * n),
      c = slot.firstChild;
    c.style.transform = still()
      ? ""
      : `perspective(760px) translate3d(${Math.sign(o) * e * 26}px,0,${-e * 90}px) rotateY(${-Math.sign(o) * e * 42}deg)`;
    slot.style.zIndex = 50 - Math.round(a * 10);
    c.style.setProperty("--dim", Math.min(0.34, a * 0.16));
    if (a < least) {
      least = a;
      best = i;
    }
  });
  if (IDS[best] !== mission) {
    mission = IDS[best];
    tick();
    [...rail_.children].forEach((x, i) => x.firstChild.setAttribute("aria-current", i === best));
    [...$("dots").children].forEach((x, i) => x.classList.toggle("on", i === best));
    $("panel").classList.add("wait");
  }
}
const toCover = i =>
  rail_.scrollTo({
    left: Math.max(0, Math.min(IDS.length - 1, i)) * 124,
    behavior: still() ? "instant" : "smooth",
  });
// The words below change once the covers have come to rest, so nothing holds up the glide.
rail_.addEventListener(
  "scroll",
  () => {
    turning ||= requestAnimationFrame(lean);
    clearTimeout(rail_.t);
    rail_.t = setTimeout(async () => {
      if ($("panel").classList.contains("wait")) {
        await panel(true);
        $("panel").classList.remove("wait");
      }
    }, 130);
  },
  { passive: true },
);
rail_.addEventListener("keydown", e => {
  const by = { ArrowLeft: -1, ArrowRight: 1 }[e.key];
  if (by) {
    e.preventDefault();
    toCover(IDS.indexOf(mission) + by);
  }
});
{
  let m = null; // a mouse has no swipe of its own
  rail_.addEventListener("pointerdown", e => {
    if (e.pointerType === "mouse") m = { x: e.clientX, at: rail_.scrollLeft, v: 0, t: e.timeStamp };
  });
  addEventListener("pointermove", e => {
    if (!m) return;
    const to = m.at - (e.clientX - m.x);
    if (Math.abs(e.clientX - m.x) > 5) {
      m.moved = true;
      rail_.classList.add("drag");
    }
    m.v = (to - rail_.scrollLeft) / Math.max(8, e.timeStamp - m.t);
    m.t = e.timeStamp;
    if (m.moved) rail_.scrollLeft = to;
  });
  addEventListener("pointerup", () => {
    if (!m) return;
    const s = m;
    m = null;
    if (s.moved) {
      rail_.was = Date.now();
      toCover(Math.round((rail_.scrollLeft + s.v * 140) / 124));
      setTimeout(() => rail_.classList.remove("drag"), 420);
    }
  });
}
function dress() {
  const key_ = IDS.map(running).join();
  if (key_ === dressed) return;
  dressed = key_;
  const at = rail_.scrollLeft,
    first = !rail_.children.length;
  rail_.replaceChildren(
    ...IDS.map((id, i) => {
      const name = ART[id],
        slot = el("div", "slot"),
        b = el("button", "cover"),
        art = el("img");
      art.src = `/cover/${id}.webp`;
      art.alt = "";
      b.append(art);
      if (running(id)) b.append(el("em", "", "On"));
      b.append(el("b", "", name));
      b.onclick = () => {
        if (Date.now() - (rail_.was || 0) > 120) toCover(i);
      };
      slot.append(b);
      return slot;
    }),
  );
  if (first) $("dots").replaceChildren(...IDS.map((_, i) => el("i", i ? "" : "on")));
  rail_.scrollLeft = at;
  lean();
}
// Draws what stands under the cover. Not while somebody types there, nor when nothing has changed, unless `fresh`.
let shown = "";
async function panel(fresh) {
  if ($("missions").hidden || !mission) return;
  if (mission === "party")
    try {
      party = await api("/api/party");
    } catch {
      return;
    }
  const now_ = mission + JSON.stringify([news[mission], mission === "party" && party, tongue]);
  const typing =
    $("panel").contains(document.activeElement) && document.activeElement.tagName === "INPUT";
  if (!fresh && (now_ === shown || typing)) return;
  shown = now_;
  $("panel").replaceChildren(...PANELS[mission](running(mission)));
}
const closeMissions = () => ($("missions").hidden = true);
$("go").onclick = () => {
  tick();
  release();
  $("missions").hidden = false;
  dressed = "";
  dress();
  $("panel").classList.remove("wait");
  panel(true);
};
$("land").onclick = closeMissions;
setInterval(() => {
  if (!$("missions").hidden && mission === "party" && party?.on) panel();
}, 1500);
