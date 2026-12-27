// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- the pad ----
// Swipe: one step each 44px, then each 34px, so a long drag walks. Rest at the end of a swipe and it keeps
// going, faster and faster. A flick carries on. Tap selects; a tap by an edge is one step that way. Hold is a long press.
(() => {
  const pad = $("pad"),
    puck = $("puck"),
    WAY = { left: [-1, 0], right: [1, 0], up: [0, -1], down: [0, 1] };
  let d = null;
  const flash = (e, ms) => {
    e.classList.add("hit");
    clearTimeout(e.off);
    e.off = setTimeout(() => e.classList.remove("hit"), ms);
  };
  const ARROW = { left: "\u2190", right: "\u2192", up: "\u2191", down: "\u2193" },
    count = puck.querySelector("b");
  let steps = 0,
    last;
  const step = way => {
    if (decked && (way === "left" || way === "right")) deck({ step: way === "right" ? 1 : -1 });
    else key(way);
    tick();
    flash(pad.querySelector(".way." + way), 120);
    steps = way === last ? steps + 1 : 1;
    last = way;
    count.textContent = steps > 1 ? `${ARROW[way]} ${steps}` : ARROW[way];
  };
  const ok = () => {
    key("ok");
    tick();
    flash($("okring"), 180);
  };

  // Lessons: a finger shows one gesture at a time, and each is put away for good once it has been done.
  const HAND =
    "M9 11.500V5a1.700 1.700 0 0 1 3.400 0v5.500l4.700 1a2.200 2.200 0 0 1 1.700 2.500l-.7 4A3 3 0 0 1 15.100 20.500h-3.400a3 3 0 0 1-2.300-1.100L5.700 15a1.600 1.600 0 0 1 2.400-2z";
  const LESSONS = [
    ["swipe", "Swipe to navigate", "Navigate", HAND + "M15.500 4.500h5M18.500 2.500l2 2-2 2"],
    ["tap", "Tap to select", "Select", HAND + "M6 5a4.700 4.700 0 0 1 9.400 0"],
    [
      "rest",
      "Swipe and hold to keep scrolling",
      "Scroll continuously",
      HAND + "M15 4.500h2M18.500 4.500h2M22 4.500h.01",
    ],
    ["edge", "Tap an arrow to step once", "Step one item", "M4 6v12M9 12h11M16 8l4 4-4 4"],
    [
      "hold",
      "Press and hold for options",
      "Open options",
      HAND + "M10.700 1.500a3.600 3.600 0 0 1 3.600 3.600",
    ],
  ];
  const NAME = {
    swipe: "Swipe",
    tap: "Tap",
    rest: "Swipe and hold",
    edge: "Tap an arrow",
    hold: "Hold",
  };
  const draw = d => {
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"),
      p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    s.setAttribute("viewBox", "0 0 24 24");
    p.setAttribute("d", d);
    s.append(p);
    return s;
  };
  let known = [];
  try {
    known = JSON.parse(localStorage.gestures || "[]");
  } catch {}
  const next = () => LESSONS.find(([id]) => !known.includes(id));
  let show, praise;
  function teach(wait = 700) {
    clearTimeout(show);
    $("ghost")
      .getAnimations()
      .forEach(a => a.cancel());
    const l = next(),
      box = $("lesson");
    box.classList.remove("done");
    box.hidden = !l;
    if (!l) return;
    box.replaceChildren(draw(l[3]), l[1].length > 32 ? "Swipe & hold to keep scrolling" : l[1]);
    if (still()) return;
    const far = Math.min(92, pad.clientWidth / 3.4),
      side = pad.clientWidth / 2 - 27,
      at = (x, o, s = 1, offset) => ({
        transform: `translateX(${x}px) scale(${s})`,
        opacity: o,
        ...(offset != null && { offset }),
      });
    const moves = {
      swipe: [
        at(-far, 0, 1.4),
        at(-far, 1, 1, 0.15),
        at(far, 1, 1, 0.6),
        at(far, 0, 1.4, 0.8),
        at(far, 0),
      ],
      tap: [at(0, 0, 1.5), at(0, 1, 1.2, 0.3), at(0, 1, 0.8, 0.42), at(0, 0, 1.9, 0.7), at(0, 0)],
      rest: [
        at(-far, 0, 1.4),
        at(-far, 1, 1, 0.1),
        at(far, 1, 1, 0.35),
        at(far, 1, 1, 0.85),
        at(far, 0, 1.4),
      ],
      edge: [
        at(side, 0, 1.5),
        at(side, 1, 1.2, 0.3),
        at(side, 1, 0.8, 0.42),
        at(side, 0, 1.9, 0.7),
        at(side, 0),
      ],
      hold: [
        at(0, 0, 1.5),
        at(0, 1, 1, 0.2),
        at(0, 1, 0.8, 0.3),
        at(0, 1, 0.8, 0.8),
        at(0, 0, 1.9),
      ],
    };
    // Shown twice, then the words stay and the finger rests: the pad is for using, not for watching.
    show = setTimeout(
      () =>
        $("ghost").animate(moves[l[0]], {
          duration: l[0] === "rest" ? 2600 : 1900,
          iterations: 2,
          easing: "ease-in-out",
        }),
      wait,
    );
  }
  function learned(id) {
    if (known.includes(id)) return;
    const was = next();
    known.push(id);
    try {
      localStorage.gestures = JSON.stringify(known);
    } catch {}
    if (was[0] !== id) return;
    const box = $("lesson");
    box.hidden = false;
    box.classList.add("done");
    box.replaceChildren(
      draw("M5 12.500l4.500 4.500L19 7.500"),
      next() ? "Nice" : "All gestures learned",
    );
    // Its own clock: a finger back on the pad must not leave the praise standing.
    clearTimeout(praise);
    praise = setTimeout(() => {
      box.classList.remove("done");
      box.hidden = true;
      if (!d) teach(500);
    }, 1300);
  }
  $("guide").firstElementChild.append(
    ...LESSONS.map(([id, , does, icon]) => {
      const li = el("li"),
        s = el("div");
      s.append(el("b", "", NAME[id]), el("br"), el("span", "", does));
      li.append(draw(icon), s);
      return li;
    }),
  );
  $("how").onclick = () => ($("guide").hidden = false);
  $("guideok").onclick = () => {
    $("guide").hidden = true;
    known = [];
    teach(300);
  };
  for (const e of [$("how"), $("guide")])
    e.addEventListener("pointerdown", x => x.stopPropagation());
  addEventListener("tab", e => e.detail === "remote" && !d && teach());
  const edge = (x, y) => {
    const r = pad.getBoundingClientRect(),
      u = (x - r.left) / r.width - 0.5,
      v = (y - r.top) / r.height - 0.5;
    return Math.max(Math.abs(u), Math.abs(v)) < 0.3
      ? null
      : Math.abs(u) > Math.abs(v)
        ? u < 0
          ? "left"
          : "right"
        : v < 0
          ? "up"
          : "down";
  };
  const again = (way, wait) => {
    clearTimeout(d.rest);
    d.rest = setTimeout(function go() {
      if (!d || d.run > 80) return;
      step(way);
      d.run++;
      if (d.moved && d.run === 2) learned("rest");
      d.rest = setTimeout(go, Math.max(75, 190 - d.run * 14));
    }, wait);
  };
  const place = e => {
    const r = pad.getBoundingClientRect();
    puck.style.translate = `${e.clientX - r.left}px ${e.clientY - r.top}px`;
  };
  pad.addEventListener("pointerdown", e => {
    if (d) return;
    pad.setPointerCapture(e.pointerId);
    place(e);
    puck.classList.add("on");
    pad.classList.add("busy");
    $("ghost")
      .getAnimations()
      .forEach(a => a.cancel());
    clearTimeout(show);
    steps = 0;
    last = null;
    count.textContent = "";
    d = {
      id: e.pointerId,
      x: e.clientX,
      y: e.clientY,
      ax: e.clientX,
      ay: e.clientY,
      t: e.timeStamp,
      n: 0,
      run: 0,
      trail: [[e.timeStamp, e.clientX, e.clientY]],
      side: edge(e.clientX, e.clientY),
    };
    if (d.side) again(d.side, 420);
    else {
      puck.classList.add("filling");
      d.long = setTimeout(() => {
        if (d) {
          d.held = true;
          hold("ok", true);
          tick();
          flash($("okring"), 200);
          count.textContent = "Holding…";
          learned("hold");
        }
      }, 550);
    }
  });
  pad.addEventListener("pointermove", e => {
    if (!d || e.pointerId !== d.id || d.held) return;
    place(e);
    d.trail.push([e.timeStamp, e.clientX, e.clientY]);
    if (d.trail.length > 12) d.trail.shift();
    if (Math.hypot(e.clientX - d.x, e.clientY - d.y) > 12 && !d.moved) {
      d.moved = true;
      clearTimeout(d.long);
      clearTimeout(d.rest);
      puck.classList.remove("filling");
    }
    if (!d.moved) return;
    for (;;) {
      const dx = e.clientX - d.ax,
        dy = e.clientY - d.ay,
        flat = Math.abs(dx) > Math.abs(dy),
        far = flat ? Math.abs(dx) : Math.abs(dy),
        size = d.n ? 34 : 44;
      if (far < size) break;
      const way = flat ? (dx < 0 ? "left" : "right") : dy < 0 ? "up" : "down";
      step(way);
      d.n++;
      d.way = way;
      d.run = 0;
      learned("swipe");
      if (flat) {
        d.ax += Math.sign(dx) * size;
        d.ay = e.clientY;
      } else {
        d.ay += Math.sign(dy) * size;
        d.ax = e.clientX;
      }
      again(way, 380);
    }
  });
  const end = e => {
    if (!d || e.pointerId !== d.id) return;
    const s = d;
    d = null;
    clearTimeout(s.long);
    clearTimeout(s.rest);
    puck.classList.remove("on", "filling");
    pad.classList.remove("busy");
    if (!$("lesson").classList.contains("done")) teach(1500);
    if (s.held) return hold("ok", false);
    if (e.type === "pointercancel") return;
    if (!s.moved) {
      if (!s.run) s.side ? (step(s.side), learned("edge")) : (ok(), learned("tap"));
      return;
    }
    const [t, x, y] = s.trail.find(p => e.timeStamp - p[0] < 90) || s.trail.at(-1),
      dx = e.clientX - x,
      dy = e.clientY - y,
      speed = Math.hypot(dx, dy) / Math.max(16, e.timeStamp - t),
      flat = Math.abs(dx) > Math.abs(dy);
    const way = flat ? (dx < 0 ? "left" : "right") : dy < 0 ? "up" : "down";
    if (!s.n) {
      const X = e.clientX - s.x,
        Y = e.clientY - s.y;
      learned("swipe");
      return step(Math.abs(X) > Math.abs(Y) ? (X < 0 ? "left" : "right") : Y < 0 ? "up" : "down");
    }
    for (let i = 0; i < Math.min(4, Math.floor((speed - 0.9) * 2.5)); i++)
      setTimeout(() => step(way), 45 * (i + 1));
  };
  for (const what of ["pointerup", "pointercancel"]) pad.addEventListener(what, end);
  const drop = () => {
    if (d) end({ type: "pointercancel", pointerId: d.id });
  };
  pad.addEventListener("lostpointercapture", drop);
  letGo.push(drop);
  pad.addEventListener(
    "touchstart",
    e => {
      if (e.touches[0].clientX < 26 || e.touches[0].clientX > innerWidth - 26) e.preventDefault();
    },
    { passive: false },
  ); // not the browser's back swipe
  pad.addEventListener("contextmenu", e => e.preventDefault());
  addEventListener("keydown", e => {
    if (
      here !== "remote" ||
      !$("missions").hidden ||
      !$("captions").hidden ||
      /INPUT|TEXTAREA/.test(document.activeElement.tagName) ||
      e.metaKey ||
      e.ctrlKey ||
      e.altKey
    )
      return;
    if ($("apps").open) return;
    const k = {
      ArrowUp: "up",
      ArrowDown: "down",
      ArrowLeft: "left",
      ArrowRight: "right",
      Enter: document.activeElement.tagName === "BUTTON" ? null : "ok",
      Escape: "back",
      Backspace: "back",
      h: "home",
      " ": document.activeElement.tagName === "BUTTON" ? null : "play_pause",
    }[e.key];
    if (k) {
      e.preventDefault();
      WAY[k] ? step(k) : k === "ok" ? ok() : key(k);
    }
  });
})();
document.querySelectorAll("[data-key]").forEach(
  b =>
    (b.onclick = () => {
      key(b.dataset.key);
      tick();
    }),
);
