// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- the playlist: a sheet with everything in it, and a + wherever there is something to watch ----
let list = { items: [], saved: [], at: -1, on: false, rev: 0 },
  lineRev = 0,
  dragging = false,
  undoes = "";
const HANDLE = "M4.500 9h15M4.500 15h15",
  PLUS = "M12 5.500v13M5.500 12h13",
  CROSS = "M7 7l10 10M17 7L7 17";
const mark = d => {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  s.setAttribute("viewBox", "0 0 24 24");
  s.innerHTML = `<path d="${d}"/>`;
  return s;
};
const howLong = s => {
  const h = Math.floor(s / 3600),
    m = Math.round((s % 3600) / 60);
  return h ? `${h} h ${m} min` : `${Math.max(1, m)} min`;
};
const oClock = t => new Date(t).toLocaleTimeString([], { hour: "numeric", minute: "2-digit" });
const videos = n => (n === 1 ? "1 video" : n + " videos");

// Every change is answered with the whole playlist.
async function playlist(body, wait) {
  if (wait) lineSays(wait, false, true);
  try {
    const r = await api("/api/playlist", body);
    lineIs(r);
    if ($("line").open) lineSays(r.said, r.undo);
    else if (r.said) say(r.said);
    return r;
  } catch (e) {
    $("line").open ? lineSays(e.message) : say(e.message);
    fetchLine(); // another phone may have been quicker
  }
}
const fetchLine = () => api("/api/playlist").then(lineIs, () => {});
function lineIs(r) {
  lineRev = r.rev;
  if (dragging) return void (lineRev = 0); // what is under the finger stays; it is asked for again after
  list = r;
  drawLine();
  drawKept();
}
let lineOff;
function lineSays(text, undo, stay) {
  clearTimeout(lineOff);
  $("linesaid").hidden = !text;
  $("linesaid").firstElementChild.textContent = text || "";
  $("lineundo").hidden = !undo;
  undoes = undo;
  if (text && !stay) lineOff = setTimeout(lineSays, Math.max(5000, text.length * 90));
}
$("lineundo").onclick = () => {
  tick();
  playlist({ do: "undo", token: undoes });
};

// Heard once a second, with everything else.
function lineNews(m) {
  if (!m) return;
  const live = active() && m.on;
  $("queue").classList.toggle("on", live);
  $("queuen").textContent = m.count || "";
  $("queue").setAttribute("aria-label", m.count ? `Playlist, ${videos(m.count)}` : "Playlist");
  $("waits").hidden = !m.count || active() || here !== "remote" || !$("tvs").hidden || decked;
  $("waitsname").textContent = m.name || "Playlist";
  const n = m.on || m.at < 0 ? Math.max(0, m.at) : m.at;
  $("waitsat").textContent = `${n + 1} of ${m.count}`;
  if (m.rev !== lineRev && ($("line").open || here === "search")) fetchLine();
  Object.assign(list, { on: m.on, at: m.at });
  if ($("line").open && !dragging) livePart();
}
const lineOpen = () => {
  tick();
  lineSays();
  drawLine();
  fetchLine().then(() => {
    const on = $("linelist").querySelector(".on");
    if (on && list.at > 2) on.scrollIntoView({ block: "center" });
  });
  if (!$("line").open) $("line").showModal();
};
$("queue").onclick = $("waitsopen").onclick = lineOpen;
$("lineclose").onclick = () => $("line").close();
$("line").onclick = e => {
  if (e.target === $("line") && e.clientY < $("line").getBoundingClientRect().top)
    $("line").close();
};
$("waitsgo").onclick = $("lineplay").onclick = async () => {
  tick();
  lineSays("Starting on TV…", false, true);
  if (!$("line").open) say("Starting on TV…", true);
  if (await playlist({ do: "resume" })) say("");
};

function drawLine() {
  const { items, at, saved } = list;
  $("linename").textContent = list.name || "Playlist";
  $("linelist").replaceChildren(...items.map(lineRow));
  $("lineempty").hidden = !!items.length;
  $("linetools").hidden = !items.length;
  $("linehint").hidden =
    items.length < 2 || !!localStorage.lineKnown || !matchMedia("(hover: none)").matches;
  $("lineagain").setAttribute("aria-pressed", !!list.again);
  $("lineshuffle").disabled = items.length - at - 1 < 2;
  $("linekept").hidden = !saved.length;
  $("linekeptlist").replaceChildren(
    ...saved.map(p => {
      const li = el("li"),
        b = el("button", "item"),
        s = el("span"),
        x = el("button", "tool");
      s.append(el("b", "", p.name), el("span", "t13 t2", videos(p.count)));
      b.append(collage(p.art), s);
      b.onclick = () => {
        tick();
        playlist({ do: "load", id: p.id }, `Starting ${p.name}…`);
        $("linebody").scrollTop = 0;
      };
      x.append(mark(CROSS));
      x.setAttribute("aria-label", `Delete ${p.name}`);
      let sure = 0;
      x.onclick = () => {
        if (Date.now() < sure) return playlist({ do: "forget", id: p.id });
        sure = Date.now() + 4000;
        lineSays(`Tap again to delete “${p.name}”`);
      };
      li.append(b, x);
      return li;
    }),
  );
  livePart();
}
const collage = arts => {
  const c = el("div", "collage");
  c.dataset.n = Math.min(4, arts.length);
  c.append(...arts.map(a => picture(`/art/${a}.jpg`, "")));
  if (!arts.length) c.append(mark(HANDLE));
  return c;
};

// What changes by itself while one looks: which one is on, how far it is, and when it all ends.
function livePart() {
  const { items, at, on } = list,
    live = on && active();
  $("lineplay").hidden = live || !items.length;
  $("lineplay").lastChild.textContent = at > 0 || items[at]?.position ? "Resume" : "Play";
  $("linerest").hidden = !(active() && (now.page || now.file));
  [...$("linelist").children].forEach(li => {
    const n = items.findIndex(x => x.id === li.dataset.id),
      is = n === at && live;
    li.classList.toggle("on", is);
    li.classList.toggle("paused", is && now.state !== "playing");
    li.classList.toggle("was", n < at);
    li.querySelector(".body").setAttribute("aria-current", is);
    const i = items[n];
    if (!i) return;
    const about = is
      ? [
          now.state === "paused" ? "Paused" : "Playing",
          now.duration && clock(now.duration - now.position) + " left",
        ]
      : [
          i.trouble ? "Didn't play: " + i.trouble : i.from,
          !i.trouble && i.length && howLong(i.length),
        ];
    li.querySelector(".t2").textContent = about.filter(Boolean).join(" · ");
    const part = is
      ? now.position / (now.duration || 1)
      : i.position && i.length
        ? i.position / i.length
        : 0;
    li.querySelector(".far").hidden = !part;
    li.querySelector(".far").style.setProperty("--p", part * 100 + "%");
  });
  const coming = items.slice(Math.max(0, live ? at + 1 : at)),
    known = coming.every(i => i.length),
    left =
      coming.reduce((n, i) => n + (i.length || 0), 0) +
      (live && now.duration ? now.duration - now.position : 0);
  $("lineabout").textContent = !items.length
    ? ""
    : [
        videos(items.length),
        left > 60 && (known ? "" : "over ") + howLong(left) + " left",
        known && live && left > 60 && "ends " + oClock(Date.now() + left * 1000),
      ]
        .filter(Boolean)
        .join(" · ");
}

function lineRow(i) {
  const li = el("li"),
    slide = el("div", "slide"),
    body = el("button", "body"),
    art = el("div", "art"),
    s = el("span"),
    out = el("button", "tool out"),
    grip = el("button", "tool grip");
  li.dataset.id = i.id;
  art.append(picture(i.art && `/art/${i.art}.jpg`, i.title.trim()[0]), el("i", "bars"));
  art.lastChild.append(el("u"), el("u"), el("u"));
  s.append(el("b", "", i.title), el("span", "t13 t2"), el("em", "far"));
  body.append(art, s);
  body.onclick = () => {
    if (li.dataset.moved) return;
    tick();
    if (li.classList.contains("on")) return run(now.state === "paused" ? "resume" : "pause");
    playlist({ do: "go", id: i.id }, "Starting on TV…");
  };
  out.append(mark(CROSS));
  out.setAttribute("aria-label", `Remove ${i.title}`);
  out.onclick = () => remove(li);
  grip.append(mark(HANDLE));
  grip.setAttribute("aria-label", `Move ${i.title}. Use the up and down arrow keys.`);
  grip.onkeydown = e => {
    const by = { ArrowUp: -1, ArrowDown: 1 }[e.key];
    if (!by) return;
    e.preventDefault();
    const to = [...li.parentNode.children].indexOf(li) + by;
    if (to < 0 || to >= list.items.length) return;
    const rows = [...li.parentNode.children].filter(x => x !== li);
    playlist({ do: "move", id: i.id, after: rows[to - 1]?.dataset.id }).then(() =>
      $("linelist").querySelector(`[data-id="${i.id}"] .grip`)?.focus(),
    );
  };
  slide.append(body, out, grip);
  li.append(el("div", "gone", "Remove"), slide);
  swipes(li, slide);
  carries(li, grip);
  return li;
}
function remove(li) {
  tick();
  localStorage.lineKnown = 1;
  li.classList.add("leaving");
  playlist({ do: "drop", id: li.dataset.id }).then(r => {
    if (r) return;
    li.classList.remove("leaving");
    li.querySelector(".slide").style.translate = "";
  });
}
// To the left and away.
function swipes(li, slide) {
  let x0,
    y0,
    by = 0,
    sure = false;
  slide.onpointerdown = e => {
    if (e.pointerType === "mouse" || e.target.closest(".tool") || li.classList.contains("on"))
      return;
    [x0, y0, by, sure] = [e.clientX, e.clientY, 0, false];
  };
  slide.onpointermove = e => {
    if (x0 === undefined) return;
    const dx = e.clientX - x0;
    if (!sure) {
      if (Math.abs(e.clientY - y0) > 8) return (x0 = undefined);
      if (dx > -8) return;
      sure = true;
      slide.setPointerCapture(e.pointerId);
      li.dataset.moved = 1;
      li.classList.add("sliding");
    }
    by = Math.min(0, dx);
    slide.style.translate = by + "px";
    li.classList.toggle("far-enough", by < -90);
  };
  const end = e => {
    if (x0 === undefined) return;
    x0 = undefined;
    li.classList.remove("sliding");
    if (sure && by < -90 && e.type === "pointerup") {
      slide.style.translate = "-100%";
      remove(li);
    } else slide.style.translate = "";
    setTimeout(() => delete li.dataset.moved, 50);
  };
  slide.onpointerup = slide.onpointercancel = end;
}
// Up and down by its handle, while the others make room.
function carries(li, grip) {
  grip.onpointerdown = e => {
    if (e.button) return;
    e.preventDefault();
    const rows = [...$("linelist").children],
      from_ = rows.indexOf(li),
      tops = rows.map(r => r.offsetTop),
      high = li.offsetHeight + (tops[1] - tops[0] - rows[0].offsetHeight || 0),
      box = $("linebody"),
      y0 = e.clientY,
      top0 = box.scrollTop;
    let to = from_,
      y = y0,
      going = true;
    dragging = true;
    tick();
    grip.setPointerCapture(e.pointerId);
    li.classList.add("held");
    $("linelist").classList.add("sorting");
    const place = () => {
      const by = y - y0 + box.scrollTop - top0,
        middle = tops[from_] + by + li.offsetHeight / 2;
      li.style.translate = `0 ${by}px`;
      const at = Math.max(
        0,
        tops.findLastIndex(t => t < middle),
      );
      if (at !== to) navigator.vibrate?.(4);
      to = at;
      rows.forEach((r, n) => {
        if (r === li) return;
        const off = n > from_ && n <= to ? -high : n < from_ && n >= to ? high : 0;
        r.style.translate = off ? `0 ${off}px` : "";
      });
    };
    const creep = () => {
      if (!going) return;
      const r = box.getBoundingClientRect(),
        near = y < r.top + 56 ? y - r.top - 56 : y > r.bottom - 56 ? y - r.bottom + 56 : 0;
      if (near) {
        box.scrollTop += near / 5;
        place();
      }
      requestAnimationFrame(creep);
    };
    creep();
    grip.onpointermove = m => {
      y = m.clientY;
      place();
    };
    grip.onpointerup = grip.onpointercancel = m => {
      going = dragging = false;
      grip.onpointermove = grip.onpointerup = grip.onpointercancel = null;
      $("linelist").classList.remove("sorting");
      li.classList.remove("held");
      rows.forEach(r => (r.style.translate = ""));
      if (m.type === "pointerup" && to !== from_) {
        localStorage.lineKnown = 1;
        const others = rows.filter(r => r !== li);
        $("linelist").insertBefore(li, others[to] || null); // at once; the Mac is told next
        playlist({ do: "move", id: li.dataset.id, after: others[to - 1]?.dataset.id });
      } else fetchLine();
    };
  };
}

$("lineshuffle").onclick = () => {
  tick();
  playlist({ do: "shuffle" });
};
$("lineagain").onclick = () => {
  tick();
  playlist({ do: "repeat", on: !list.again });
};
$("lineclear").onclick = () => {
  tick();
  playlist({ do: "clear" });
};
$("linesave").onclick = () => {
  tick();
  $("linekeep").hidden = false;
  $("linekeepname").value = list.name || "";
  $("linekeepname").focus();
};
$("linekeep").onsubmit = async e => {
  e.preventDefault();
  if (await playlist({ do: "save", name: $("linekeepname").value.trim() || "My Playlist" }))
    $("linekeep").hidden = true;
};
$("linekeepno").onclick = () => ($("linekeep").hidden = true);
$("linerest").onclick = () => {
  tick();
  playlist({ do: "rest" }, "Looking for the other episodes…");
};
const askForLine = words => {
  $("line").close();
  ask(words);
};
$("linefill").onclick = () => {
  tick();
  askForLine(
    list.items.length
      ? "Add five more to the end of my playlist that go well with what is in it. Do not start anything."
      : "Make me a playlist for tonight from what I like, and start it.",
  );
};
$("lineadd").onsubmit = async e => {
  e.preventDefault();
  const t = $("linewhat").value.trim();
  if (!t) return $("linewhat").focus();
  $("linewhat").blur();
  if (!/^(https?:\/\/|www\.|youtu)/i.test(t)) {
    $("linewhat").value = "";
    return askForLine(`Add this to the end of my playlist, and do not start it: ${plain(t)}`);
  }
  const link = /^https?:/i.test(t) ? t : "https://" + t;
  if (await playlist({ do: "link", link }, "Reading the link…")) $("linewhat").value = "";
};

// ---- the + ----
const addThis = item => playlist({ do: "add", items: [item] });
function addable(thing, name, add) {
  const box = el("div", "addable"),
    b = el("button", "add");
  b.append(mark(PLUS));
  b.setAttribute("aria-label", `Add ${name} to playlist`);
  b.onclick = async () => {
    tick();
    b.disabled = true;
    const r = await add();
    b.disabled = false;
    if (!r?.items) return;
    b.classList.add("added");
    setTimeout(() => b.classList.remove("added"), 1600);
  };
  box.append(thing, b);
  return box;
}
const askToAdd = (title, about) => () =>
  ask(
    `Add ${plain(title)}${about ? ` (${plain(about)})` : ""} to the end of my playlist, and do not start it. Look in my libraries, on my sites and the services I have; if it is a series, the episode I am at.`,
  );
// On the page where one looks for something to watch: the playlist itself, and the kept ones.
function drawKept() {
  const box = $("keptreel");
  if (!box) return;
  const tile = (arts, name, small, go) => {
    const b = el("button", "poster keptlist");
    b.append(collage(arts), el("b", "", name), el("span", "t13 t2", small));
    b.onclick = go;
    return b;
  };
  const arts = [...new Set(list.items.map(i => i.art).filter(Boolean))].slice(0, 4),
    n = list.items.length;
  box.replaceChildren(
    tile(arts, list.name || "Playlist", n ? videos(n) : "Empty. Tap to fill it", lineOpen),
    ...list.saved.map(p =>
      tile(p.art, p.name, videos(p.count) + ", saved", () => {
        tab("remote");
        say(`Starting ${p.name}…`, true);
        playlist({ do: "load", id: p.id }).then(r => r && say(""));
      }),
    ),
  );
}
