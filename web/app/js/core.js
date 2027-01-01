// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- what every other file uses. They all share one scope, in the order app.html names them ----
const $ = id => document.getElementById(id),
  PLAY = "M8 5v14l11-7z",
  PAUSE = "M7 5h3.6v14H7zM13.4 5H17v14h-3.6z",
  SEND = "M12 19V5M5.500 11.500L12 5l6.500 6.500",
  STOP = "M8 8h8v8H8z";
const clock = s => {
  s = Math.floor(s || 0);
  const h = Math.floor(s / 3600),
    m = Math.floor(s / 60) % 60;
  return (h ? h + ":" + String(m).padStart(2, 0) : m) + ":" + String(s % 60).padStart(2, 0);
};
const el = (tag, cls, text) => {
  const e = document.createElement(tag);
  if (cls) e.className = cls;
  if (text != null) e.textContent = text;
  return e;
};
let now = {},
  held = 0,
  busy = false,
  subsOn = true,
  all = [],
  talk = { messages: [], busy: false },
  here = "remote",
  away = false;

async function api(path, body) {
  let r;
  try {
    r = await fetch(
      path,
      body
        ? {
            method: "POST",
            headers: { "Content-Type": "application/json", "X-TV": "1" },
            body: JSON.stringify(body),
          }
        : {},
    );
  } catch {
    throw new Error("Can't reach your Mac. Make sure it's awake and on the same Wi-Fi.");
  }
  if (r.status === 403) location.reload();
  const j = await r.json();
  if (j.error) {
    const said = [j.error.message, j.error.hint].filter(Boolean).join(". ");
    throw Object.assign(new Error(said), { code: j.error.code });
  }
  return j;
}
let sayTimer;
function say(t, stay) {
  clearTimeout(sayTimer);
  $("say").hidden = !t;
  $("say").firstElementChild.textContent = t || "";
  $("say").classList.toggle("leads", !!settingsNamed(t) || /added to playlist$/i.test(t || ""));
  // Long enough to read it, and to walk to the Mac or the TV with what it says.
  if (t && !stay) sayTimer = setTimeout(say, Math.min(20000, Math.max(5000, t.length * 110)));
}
$("say").onclick = () => {
  const page = $("say").textContent.match(/https:\/\/\S+/);
  const there = settingsNamed($("say").textContent),
    toLine = /added to playlist$/i.test($("say").textContent);
  if (page) open(page[0], "_blank");
  say();
  if (there) openSettings(there[1]);
  if (toLine) lineOpen();
};
const tick = () => navigator.vibrate?.(8);
const still = () => matchMedia("(prefers-reduced-motion:reduce)").matches;
