// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- apps: what you are part-way through, then every app and input ----
const SHELF = [
  ["Netflix", "netflix"],
  ["YouTube", "youtube"],
  ["Disney+", "disney"],
  ["Prime Video", "prime"],
  ["Hulu", "hulu"],
  ["Max", "max"],
  ["Tubi", "tubi"],
  ["Plex", "plex"],
  ["Jellyfin", "jellyfin"],
  ["Pluto TV", "pluto"],
  ["RetroCrush", "retrocrush"],
  ["Crunchyroll", "crunchyroll"],
];
const PLAIN = [
  [
    "Inputs",
    "input",
    "M4 6.500A1.500 1.500 0 0 1 5.500 5h13A1.500 1.500 0 0 1 20 6.500v9a1.500 1.500 0 0 1-1.500 1.500h-13A1.500 1.500 0 0 1 4 15.500zM9 20h6M8 11h7M12.500 8.500L15 11l-2.500 2.500",
  ],
  [
    "TV Settings",
    "settings",
    "M4 8h9M17 8h3M4 16h3M11 16h9M15 5.800a2.200 2.200 0 1 1 0 4.400 2.200 2.200 0 0 1 0-4.400zM9 13.800a2.200 2.200 0 1 1 0 4.400 2.200 2.200 0 0 1 0-4.400z",
  ],
];
const picture = (src, words) => {
  if (!src) return el("span", "", words);
  const i = el("img");
  i.src = src;
  i.alt = "";
  i.draggable = false;
  i.onerror = () => i.replaceWith(el("span", "", words));
  return i;
};
{
  const item = (cls, name, face, go) => {
    const b = el("button", cls),
      f = el("div", "face");
    f.append(face);
    b.append(f, name);
    b.onclick = () => {
      $("apps").close();
      tick();
      go();
    };
    return b;
  };
  const drawn_ = d => {
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"),
      p = document.createElementNS("http://www.w3.org/2000/svg", "path");
    s.setAttribute("viewBox", "0 0 24 24");
    p.setAttribute("d", d);
    s.append(p);
    return s;
  };
  $("shelf").fill = have =>
    $("shelf").replaceChildren(
      ...SHELF.filter(([, app]) => have.includes(app)).map(([name, app]) =>
        item(app, name, picture(`/icon/${app}.jpg`, name[0]), () => {
          say(`Opening ${name}…`);
          api("/api/launch", { app }).catch(e => say(e.message));
        }),
      ),
      ...PLAIN.map(([name, k, d]) => item("plain", name, drawn_(d), () => key(k))),
    );
  $("shelf").fill(SHELF.slice(0, 7).map(s => s[1]));
}
async function stock() {
  api("/api/apps")
    .then(r => {
      const k = r.apps.join();
      if (k !== $("shelf").dataset.has) {
        $("shelf").dataset.has = k;
        $("shelf").fill(r.apps);
      }
    })
    .catch(() => {});
  let v;
  try {
    v = (await api("/api/shelf")).items[0];
  } catch {
    return;
  }
  if (!v) return $("kept").replaceChildren();
  const b = el("button"),
    f = el("div", "face"),
    t = el("div"),
    bar = el("i");
  f.append(picture(v.art && `/art/${v.art}.jpg`, v.title[0]));
  bar.style.setProperty("--done", (v.duration ? (v.position / v.duration) * 100 : 50) + "%");
  t.append(el("b", "", v.title), el("span", "t13 t2", `Resume from ${clock(v.position)}`), bar);
  b.append(f, t);
  b.onclick = () => {
    $("apps").close();
    act("/api/open", { title: v.title, url: v.url, file: v.file }, `Resuming ${v.title}…`);
  };
  $("kept").replaceChildren(b);
}
$("frommac").onclick = () => {
  tick();
  fromMac();
};
$("launcher").onclick = () => {
  tick();
  $("apps").showModal();
  stock();
};
$("apps").onclick = e => {
  if (e.target === $("apps") && e.clientY < $("apps").getBoundingClientRect().top)
    $("apps").close();
}; // outside it
stock();
$("linkstart").onclick = async () => {
  try {
    await api("/api/link", { start: true });
    $("linkgo").hidden = true;
    $("linkform").hidden = false;
    $("linkcode").focus();
  } catch (e) {
    say(e.message);
  }
};
$("linkform").onsubmit = async e => {
  e.preventDefault();
  try {
    await api("/api/link", { code: $("linkcode").value.trim() });
    say("Remote paired");
  } catch (x) {
    say(x.message);
    $("linkgo").hidden = false;
    $("linkform").hidden = true;
  } finally {
    $("linkcode").value = "";
  }
};
