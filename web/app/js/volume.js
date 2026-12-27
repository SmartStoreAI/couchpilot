// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- volume ----
// Press - or +, or slide. One slide can never be loud: the rail ends at 40, and however fast the finger, the sound
// climbs about 14 a second and stops when it lifts. Going down is at once. Past 40, + must be pressed; held, it waits at 40, 60 and 80.
const RAIL = 40,
  STOPS = [40, 60, 80];
let volume = 0,
  muted = false,
  want = null,
  steps = 0,
  volBusy = false,
  volHeld = 0,
  unmute = false;
function loud(s) {
  if (s && Date.now() > volHeld) {
    if (s.volume != null) volume = s.volume;
    if ("muted" in s) muted = s.muted;
  }
  const rail = $("rail");
  rail.style.setProperty("--v", Math.min(1, volume / Math.max(RAIL, volume)));
  rail.setAttribute("aria-valuenow", volume);
  document.querySelector(".vol").classList.toggle("off", muted);
  $("volword").textContent = muted ? "" : volume > RAIL ? "Loud" : "Volume";
  $("volume").textContent = muted ? "Muted" : volume;
  $("mute").classList.toggle("on", muted);
  $("mute").setAttribute("aria-pressed", muted);
  $("mute").setAttribute("aria-label", muted ? "Unmute" : "Mute");
  $("muteshape").setAttribute(
    "d",
    muted
      ? "M16 9.500l5 5M21 9.500l-5 5"
      : volume === 0
        ? ""
        : volume < 15
          ? "M15.500 9a4.200 4.200 0 0 1 0 6"
          : "M15.500 9a4.200 4.200 0 0 1 0 6M18 6.500a7.800 7.800 0 0 1 0 11",
  );
}
// A slide sends the level it is at; a press sends a step, which the Mac adds to what the TV is really at. The Mac has the last word on how loud.
async function setVolume(v, step) {
  v = Math.round(Math.max(0, Math.min(100, v)));
  if (v === volume && !muted) return;
  if (step) {
    steps += v - volume;
    want = null;
  } else {
    want = v;
    steps = 0;
  }
  volume = v;
  volHeld = Date.now() + 900;
  if (muted) {
    muted = false;
    unmute = true;
  }
  loud();
  if (volBusy) return;
  volBusy = true;
  while (want !== null || steps) {
    const body = {
      ...(want !== null ? { level: want } : { step: steps }),
      ...(unmute && { mute: false }),
    };
    want = null;
    steps = 0;
    unmute = false;
    try {
      await api("/api/volume", body);
    } catch (e) {
      say(e.message);
      break;
    }
  }
  volBusy = false;
}
(() => {
  const row = document.querySelector(".vol"),
    rail = $("rail");
  let d = null;
  const nudge = by => {
    setVolume(volume + by, true);
    tick();
  };
  const act = {
    mute() {
      muted = !muted;
      volHeld = Date.now() + 2500;
      loud();
      tick();
      api("/api/volume", { mute: muted }).catch(e => {
        muted = !muted;
        loud();
        say(e.message);
      });
    },
    quieter: () => nudge(-1),
    louder: () => nudge(1),
  };
  // While a finger slides, the sound walks towards it: at once down, a step at a time up.
  const walk = () => {
    if (!d?.moved) return;
    if (d.to < volume) setVolume(d.to);
    else if (d.to > volume) {
      setVolume(volume + 1);
      if (volume === RAIL) tick();
    }
    d.walk = setTimeout(walk, 70);
  };
  row.addEventListener("pointerdown", e => {
    if (d) return;
    const b = e.target.closest("button")?.id;
    d = { id: e.pointerId, x: e.clientX, from: volume, b, n: 0 };
    try {
      row.setPointerCapture(e.pointerId);
    } catch {}
    if (b === "quieter" || b === "louder")
      d.t = setTimeout(function go() {
        if (!d || d.moved || d.n++ > 60) return;
        const was = volume;
        act[b]();
        if (b === "louder" && STOPS.includes(volume) && was < volume) return;
        d.t = setTimeout(go, b === "louder" ? 170 : 80);
      }, 400);
  });
  row.addEventListener("pointermove", e => {
    if (!d || e.pointerId !== d.id) return;
    const dx = e.clientX - d.x;
    if (!d.moved && Math.abs(dx) > 7) {
      d.moved = true;
      d.x = e.clientX;
      clearTimeout(d.t);
      rail.classList.add("drag");
      walk();
    }
    if (d.moved)
      d.to = Math.round(
        Math.max(
          0,
          Math.min(
            Math.max(RAIL, d.from),
            d.from + ((e.clientX - d.x) / rail.clientWidth) * Math.max(RAIL, d.from),
          ),
        ),
      );
  });
  const end = e => {
    if (!d || (e && e.pointerId !== d.id)) return;
    const s = d;
    d = null;
    clearTimeout(s.t);
    clearTimeout(s.walk);
    rail.classList.remove("drag");
    if (e?.type !== "pointerup" || s.moved || s.n) return;
    if (s.b) return act[s.b]();
    const r = rail.getBoundingClientRect();
    nudge(
      e.clientX < r.left + r.width * Math.min(1, volume / Math.max(RAIL, volume))
        ? -2
        : volume < RAIL
          ? 2
          : 0,
    );
  };
  for (const what of ["pointerup", "pointercancel", "lostpointercapture"])
    row.addEventListener(what, end);
  row.addEventListener("keydown", e => {
    if (e.repeat && (e.key === "Enter" || e.key === " ") && e.target.closest("button"))
      e.preventDefault();
  }); // one press, one step
  row.addEventListener("click", e => {
    const b = e.target.closest("button")?.id;
    if (b && !e.detail) act[b]();
  }); // a keyboard's or a screen reader's press
  letGo.push(() => end());
  rail.onkeydown = e => {
    const by = { ArrowRight: 1, ArrowUp: 1, ArrowLeft: -1, ArrowDown: -1 }[e.key];
    if (!by) return;
    e.preventDefault();
    e.stopPropagation();
    if (!(e.repeat && by > 0 && volume >= RAIL)) nudge(by);
  };
})();
