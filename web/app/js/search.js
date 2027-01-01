// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- search: this Mac's videos, their libraries, films and shows ----
function files() {
  const q = $("find").value.trim().toLowerCase(),
    some = all.filter(v => v.name.toLowerCase().includes(q));
  $("files").replaceChildren(
    ...some.map(v => {
      const li = el("li", v.file === now.file ? "on" : ""),
        b = el("button", "item"),
        s = el("span"),
        size =
          v.size_mb >= 1000 ? (v.size_mb / 1000).toFixed(1) + " GB" : Math.round(v.size_mb) + " MB";
      s.append(
        el("b", "", v.name),
        el(
          "span",
          "t13 t2",
          [v.folder, size, v.position ? "continues at " + clock(v.position) : ""]
            .filter(Boolean)
            .join(", "),
        ),
      );
      if (v.position && v.duration) {
        const p = el("progress");
        p.max = v.duration;
        p.value = v.position;
        p.setAttribute("aria-label", "Progress");
        s.append(p);
      }
      b.append(s);
      b.onclick = () => {
        tab("remote"); // where it can be seen starting
        run("play", "--", v.file);
      };
      li.append(
        addable(b, v.name, () => addThis({ file: v.file, title: v.name, length: v.duration })),
      );
      return li;
    }),
  );
  $("filesh").hidden = $("files").hidden = !some.length && !!q;
  if (!some.length && !q)
    $("files").append(
      el("li", "item t2", "No videos found in Downloads, Movies, Desktop, or Documents."),
    );
}
const plain = t =>
  String(t || "")
    .replace(/[\[\]<>"\n]+/g, " ")
    .slice(0, 80);
// One box for everything: your files as you type, films and shows a moment later, and ways to take the words further.
let asked = 0,
  pause;
function ways(q) {
  const way = (mark, name, small, go) => {
    const li = el("li"),
      b = el("button", "item"),
      s = el("span");
    s.append(el("b", "", name), el("span", "t13 t2", small));
    b.append(mark, s);
    b.onclick = () => {
      tick();
      $("find").blur();
      go();
    };
    li.append(b);
    return li;
  };
  const icon = (d, cls) => {
    const m = el("div", "mark " + (cls || ""));
    m.innerHTML = `<svg viewBox="0 0 24 24"><path d="${d}"/></svg>`;
    return m;
  };
  const tube = el("div", "mark"),
    i = el("img");
  i.src = "/icon/youtube.jpg";
  i.alt = "";
  tube.append(i);
  const onTV = (where, words) => {
    say(words);
    api("/api/search", { q, where }).then(
      () => tab("remote"),
      e => say(e.message),
    );
  };
  $("ways").replaceChildren(
    way(
      icon(
        "M12 3l1.900 5.100L19 10l-5.100 1.900L12 17l-1.900-5.100L5 10l5.100-1.900zM19 16l.8 2.200L22 19l-2.200.8L19 22l-.8-2.200L16 19l2.200-.8z",
        "blue",
      ),
      `Ask Spudnik about \u201c${q}\u201d`,
      "Search the web and your saved websites",
      () => ask(q),
    ),
    way(tube, "Search YouTube", "Open results on your TV", () =>
      onTV("youtube", "Opening YouTube on TV…"),
    ),
    way(
      icon("M5 4h14a2 2 0 0 1 2 2v9.500a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2zM8.500 21h7"),
      "Search All TV Apps",
      "Search across installed apps",
      () => onTV("tv", "Searching TV…"),
    ),
  );
}
const poster = (t, small, go) => {
  const b = el("button", "poster"),
    a = el("div", "art");
  a.append(picture(t.art && `/art/${t.art}.jpg`, t.title));
  b.append(a, el("b", "", t.title), el("span", "t13 t2", small.filter(Boolean).join(", ")));
  b.onclick = go;
  return b;
};
// Something in a library: its series start where they are at, so they have no title of their own here.
const inLibrary = (i, small) =>
  addable(
    poster(i, small, () => putOn(i)),
    i.title,
    () =>
      addThis({
        url: i.ref,
        title: i.title,
        about: i.about,
        art: i.art,
        series: i.kind === "series" || i.kind === "show",
      }),
  );
const putOn = i =>
  act(
    "/api/open",
    { url: i.ref, title: i.kind === "series" || i.kind === "show" ? undefined : i.title },
    `Starting ${i.title}…`,
  );
let shelved = 0;
// What to watch when nothing has been typed: their own libraries, then what is good in anime, then the free classics.
async function rows() {
  if (Date.now() - shelved < 120000) return;
  shelved = Date.now();
  let r;
  try {
    r = await api("/api/media");
  } catch {
    shelved = 0;
    return;
  }
  const reel = (name, items) => {
    if (!items.length) return [];
    const g = el("div", "reel tight");
    g.append(...items);
    return [el("h2", "", name), g];
  };
  const own = r.rows.filter(x => !x.name.startsWith("Classic Films")),
    old = r.rows.filter(x => x.name.startsWith("Classic Films")),
    lib = x =>
      reel(
        x.name,
        x.items.map(i => inLibrary(i, [i.about])),
      );
  const show = m =>
    addable(
      poster(m, [m.where.join(", ") || m.about], () =>
        ask(
          `Put on ${plain(m.title)} (${plain(m.about)}). Look in my libraries, on my sites and the services I have; start where I left off, or at the first episode.`,
        ),
      ),
      m.title,
      askToAdd(m.title, m.about),
    );
  const keptPlace = () => {
    const box = el("div", "reel tight");
    box.id = "keptreel";
    return [el("h2", "", "Playlists"), box];
  };
  $("rows").replaceChildren(
    ...keptPlace(),
    ...reel(
      "Continue Watching",
      r.on.map(i => inLibrary(i, [i.position ? "From " + clock(i.position) : i.about])),
    ),
    ...own.flatMap(lib),
    ...r.anime.flatMap(x => reel(x.name, x.items.map(show))),
    ...old.flatMap(lib),
  );
  fetchLine();
  if (r.trouble.length) $("rows").prepend(el("p", "t13 t2", r.trouble.join(". ")));
}
// Every saved website at once. That takes some seconds, so it waits until one has stopped typing.
let onSitesSoon;
function onSites(q, mine) {
  clearTimeout(onSitesSoon);
  for (const id of ["onsitesh", "onsitessay", "onsites"]) $(id).hidden = true;
  if (q.length < 3) return;
  onSitesSoon = setTimeout(async () => {
    $("onsitesh").hidden = $("onsitessay").hidden = false;
    $("onsitessay").textContent = "Searching all of your websites…";
    let r;
    try {
      r = await api("/api/search/sites?q=" + encodeURIComponent(q));
    } catch (e) {
      if (mine === asked) $("onsitessay").textContent = e.message;
      return;
    }
    if (mine !== asked) return;
    $("onsitesh").hidden = !r.sites;
    const missed =
        r.missed
          .map(m => m.host)
          .slice(0, 4)
          .join(", ") + (r.missed.length > 4 ? ` and ${r.missed.length - 4} more` : ""),
      told = [
        r.found.length ? "" : `Not found on ${r.sites - r.missed.length} of ${r.sites} websites.`,
        r.missed.length ? `Couldn't search ${missed}.` : "",
      ];
    $("onsitessay").textContent = told.filter(Boolean).join(" ");
    $("onsitessay").hidden = !r.sites || !$("onsitessay").textContent;
    $("onsites").hidden = !r.found.length;
    $("onsites").replaceChildren(
      ...r.found.map(f => {
        const li = el("li"),
          b = el("button", "item"),
          s = el("span");
        s.append(
          el("b", "", f.title),
          el("span", "t13 t2", f.from + (f.maybe ? " · maybe, under another name" : "")),
        );
        b.append(s);
        b.onclick = () =>
          ask(
            `Put on ${plain(f.title)}. If it is a series, start where I left off, or at the first episode. Its page: ${f.url}`,
          );
        li.append(addable(b, f.title, askToAdd(f.title, "its page: " + f.url)));
        return li;
      }),
    );
  }, 1100);
}
function find() {
  const q = $("find").value.trim(),
    mine = ++asked;
  files();
  $("results").hidden = !q;
  $("rows").hidden = !!q;
  clearTimeout(pause);
  onSites(q, mine);
  if (!q) return;
  ways(q);
  pause = setTimeout(async () => {
    let r;
    try {
      r = await api("/api/search?q=" + encodeURIComponent(q));
    } catch {
      return;
    }
    if (mine !== asked) return;
    $("mineh").hidden = !r.mine.length;
    $("mine").replaceChildren(...r.mine.slice(0, 12).map(i => inLibrary(i, [i.about, i.from])));
    $("titlesh").hidden = !r.titles.length;
    $("titles").replaceChildren(
      ...r.titles.slice(0, 9).map(t => {
        const b = el("button", "poster"),
          a = el("div", "art");
        a.append(picture(t.art && `/art/${t.art}.jpg`, t.title));
        b.append(a, el("b", "", t.title), el("span", "t13 t2", t.about));
        b.onclick = () =>
          ask(
            `Play ${plain(t.title)} (${plain(t.about)}) on the TV. Look on my sites and the services I have; if it is a series, start where I left off, or at the first episode.`,
          );
        return addable(b, t.title, askToAdd(t.title, t.about));
      }),
    );
  }, 260);
}
async function load() {
  try {
    all = (await api("/api/videos")).items;
    files();
  } catch {}
}
