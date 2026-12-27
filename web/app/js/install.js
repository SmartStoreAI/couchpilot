// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- on the home screen ----
// Which taps it takes. Nothing tells a page which toolbar Safari shows, so both ways to Share stand in one step.
const UA = navigator.userAgent,
  INAPP = document.documentElement.classList.toggle("inapp", UA.includes("CouchPilotMac")),
  IOS = /iPhone|iPad|iPod/.test(UA) || (/Macintosh/.test(UA) && navigator.maxTouchPoints > 1),
  DROID = /Android/.test(UA),
  onHome = navigator.standalone === true || matchMedia("(display-mode: standalone)").matches;
const GLYPH = {
  more: '<svg class="f" viewBox="0 0 24 24"><circle cx="5.500" cy="12" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="18.500" cy="12" r="2"/></svg>',
  dots: '<svg class="f" viewBox="0 0 24 24"><circle cx="12" cy="5.500" r="2"/><circle cx="12" cy="12" r="2"/><circle cx="12" cy="18.500" r="2"/></svg>',
  lines: '<svg viewBox="0 0 24 24"><path d="M5 7h14M5 12h14M5 17h14"/></svg>',
  share:
    '<svg viewBox="0 0 24 24"><path d="M8 9.500H6.500a1.500 1.500 0 0 0-1.500 1.500v8a1.500 1.500 0 0 0 1.500 1.500h11a1.500 1.500 0 0 0 1.500-1.500v-8a1.500 1.500 0 0 0-1.500-1.500H16M12 15V3.500M8.500 6.500L12 3l3.500 3.500"/></svg>',
  plus: '<svg viewBox="0 0 24 24"><rect x="4" y="4" width="16" height="16" rx="4.500"/><path d="M12 8.500v7M8.500 12h7"/></svg>',
  done: '<svg viewBox="0 0 24 24"><path d="M5 12.500l4.500 4.500L19 7.500"/></svg>',
};
const WAYS = {
  safari: [
    [
      "more",
      +UA.match(/Version\/(\d+)/)?.[1] >= 27
        ? "Tap the <b>menu button</b> by the address, then <b>Share</b>"
        : "Tap <b>•••</b>, then <b>Share</b>",
      "If you see the Share icon, tap that instead",
    ],
    ["plus", "Tap <b>Add to Home Screen</b>", "Not there? Tap <b>View More</b> first"],
    ["done", "Tap <b>Add</b>"],
  ],
  iother: [
    ["share", "Tap <b>Share</b> in the address bar"],
    ["plus", "Tap <b>Add to Home Screen</b>", "Not there? Tap <b>View More</b> first"],
    ["done", "Tap <b>Add</b>"],
  ],
  chrome: [
    ["dots", "Tap <b>⋮</b> at the top right"],
    ["plus", "Tap <b>Install and create shortcut</b>", "Older versions: <b>Add to Home screen</b>"],
    ["done", "Tap <b>Create shortcut</b>, then <b>Add</b>"],
  ],
  samsung: [
    ["lines", "Tap <b>☰</b> at the bottom right"],
    ["plus", "Tap <b>Add page to</b>, then <b>Home screen</b>"],
    ["done", "Tap <b>Add</b>"],
  ],
  firefox: [
    ["dots", "Tap <b>⋮</b>, then <b>More</b>"],
    ["plus", "Tap <b>Add to Home screen</b>"],
    ["done", "Tap <b>Add</b>"],
  ],
};
let ask_ = null;
addEventListener("beforeinstallprompt", e => {
  e.preventDefault();
  ask_ = e;
  if (!$("install").hidden) install();
});
addEventListener("appinstalled", () => {
  ask_ = null;
  $("install").hidden = true;
});
function install() {
  const way = IOS
    ? /CriOS|FxiOS|EdgiOS/.test(UA)
      ? "iother"
      : "safari"
    : /SamsungBrowser/.test(UA)
      ? "samsung"
      : /Firefox/.test(UA)
        ? "firefox"
        : "chrome";
  $("demo").classList.toggle("top", way === "iother" || way === "chrome" || way === "firefox");
  $("demo").querySelector(".bar b").innerHTML = GLYPH[WAYS[way][0][0]];
  $("instgo").hidden = !ask_;
  $("inststeps").hidden = !!ask_;
  $("inststeps").innerHTML = WAYS[way]
    .map(
      ([g, t, small]) =>
        `<li><i>${GLYPH[g]}</i><span>${t}${small ? `<small>${small}</small>` : ""}</span></li>`,
    )
    .join("");
  const tab_ = DROID && !isSecureContext;
  $("instwhy").textContent = tab_ ? "Open it with one tap." : "Open it like any app, full screen.";
  $("instnote").textContent = tab_
    ? "It opens in your browser. For full screen, turn on Away From Home, then pair again with Anywhere."
    : "";
  $("install").hidden = false;
}
$("instno").onclick = () => {
  $("install").hidden = true;
  try {
    localStorage.installSeen = 1;
  } catch {}
};
$("instgo").onclick = async () => {
  const e = ask_;
  ask_ = null;
  await e.prompt();
  $("instno").onclick();
};
