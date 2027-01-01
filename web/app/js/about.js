// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- what is playing, in words: its whole title, and the page behind the i. Neither touches the film or asks Spudnik ----
function titled(text) {
  const h = $("title");
  if (h.dataset.is === text) return; // drawn every second: a new one would start its way again
  h.dataset.is = text;
  h.replaceChildren(el("span", "", text));
  measure();
}
function measure() {
  const h = $("title"),
    s = h.firstElementChild;
  if (!s || !h.clientWidth) return;
  h.classList.remove("runs");
  const over = s.offsetWidth - h.clientWidth;
  if (over < 3) return;
  h.style.setProperty("--by", -(over + 20) + "px");
  h.style.setProperty("--takes", 7 + over / 18 + "s"); // slow enough to read
  h.classList.add("runs");
}
let titleRoom = 0;
new ResizeObserver(([e]) => {
  const room = Math.round(e.contentRect.width);
  if (Math.abs(room - titleRoom) > 9) measure(); // running makes it 8 wider
  titleRoom = room;
}).observe($("title"));
const episodeOf = t => {
  const both = t.match(/\bS(\d{1,2})\s?E(\d{1,4})\b/i),
    one =
      t.match(/\b(?:episode|ep\.?|tập|tap|folge|episodio|épisode)\s*#?(\d{1,4})\b/i) ||
      t.match(/第\s*(\d{1,4})\s*[話话集]/);
  return both ? `Season ${+both[1]}, episode ${+both[2]}` : one ? String(+one[1]) : "";
};
const fromWhere = s => {
  if (s.file) return "Your Mac";
  try {
    return new URL(s.page).protocol.startsWith("http")
      ? new URL(s.page).hostname.replace(/^www\./, "")
      : upper(s.page.split(":")[0]);
  } catch {
    return "";
  }
};
const upper = t => t[0].toUpperCase() + t.slice(1);
function about() {
  const left = now.duration && now.state === "playing" ? now.duration - now.position : 0,
    rows = [
      ["Episode", episodeOf(now.title || "")],
      ["From", fromWhere(now)],
      ["Position", now.duration ? `${clock(now.position)} of ${clock(now.duration)}` : "Live"],
      [
        "Ends at",
        left > 0 &&
          new Date(Date.now() + left * 1000).toLocaleTimeString([], {
            hour: "numeric",
            minute: "2-digit",
          }),
      ],
      [
        "Up next",
        (news.lineup?.on && news.lineup.next) || (now.next ? "Next episode, automatically" : ""),
      ],
    ].filter(([, what]) => what);
  $("aboutname").textContent = now.title || "Video";
  $("aboutrows").replaceChildren(
    ...rows.flatMap(([name, what]) => [el("dt", "", name), el("dd", "", what)]),
  );
}
$("eye").onclick = () => {
  tick();
  about();
  $("aboutscene").hidden = !$("now").classList.contains("seen");
  if (!$("aboutscene").hidden) $("aboutscene").src = $("scene").src;
  $("about").showModal();
};
$("aboutclose").onclick = () => $("about").close();
$("aboutask").onclick = () => {
  $("about").close();
  tab("ask");
};
$("about").onclick = e => {
  if (e.target === $("about") && e.clientY < $("about").getBoundingClientRect().top)
    $("about").close();
}; // outside it
