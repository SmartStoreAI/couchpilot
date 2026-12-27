// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: Screen Access, so that Spudnik can see the TV's own screen ----
const SCREEN = {
  getting: "Connecting…",
  asks: "Check your TV. Select Always allow, then OK.",
  off: "Your TV didn't answer. Check that it is on and debugging is turned on, then press Connect.",
  unpaired: "Your TV needs a pairing code.",
  refused: "Pairing failed. Get a new code on your TV and keep it on the screen.",
  failed: "Download failed. Check your connection and try again.",
  missing: "",
  on: "Connected. Spudnik can see your TV's screen.",
};
let screenPoll, screenNow, screenTried;
function screenSays(text) {
  if ($("screensaid").textContent !== text) $("screensaid").textContent = text; // said aloud once
}
function screenShows(state) {
  const before = screenNow,
    coded = !$("screenpair").hidden;
  screenNow = state;
  screenSays(SCREEN[state] ?? "");
  $("screensteps").hidden = state === "on";
  $("screenpair").hidden = !(
    ["unpaired", "refused"].includes(state) ||
    (coded && state === "getting")
  );
  // Not `disabled`: that would throw the keyboard back to the top of the page.
  for (const b of [$("screengo"), $("screenpair").querySelector("button")])
    b.setAttribute("aria-disabled", state === "getting");
  $("screengo").hidden = state === "on";
  $("screengo").classList.toggle("ink", $("screenpair").hidden);
  $("screenterms").hidden = !["", "missing", "failed", "getting"].includes(state);
  if (before === state) return;
  if (state === "unpaired" || (state === "refused" && screenTried)) $("screencode").focus();
  if (state === "on") {
    if (screenTried) $("screensaid").focus();
    ready();
  }
}
// Follows the TV for as long as the page is open, whoever pressed Connect and however long the download takes.
async function screenWatch() {
  clearTimeout(screenPoll);
  if (opened !== "screen") return;
  let rest = 4000;
  try {
    const { state } = await api("/api/screen");
    // Nobody has pressed anything yet, so a TV that does not answer is not a problem to report.
    screenShows(state === "off" && !screenTried ? "" : state);
    if (state === "on") return;
    if (state === "getting" || state === "asks") rest = 1500;
  } catch (e) {
    screenShows("");
    screenSays(e.code === "no_tv_chosen" ? "Select your TV first: Settings → TV." : e.message);
  }
  clearTimeout(screenPoll);
  screenPoll = setTimeout(screenWatch, rest);
}
function screenAccess() {
  page("screen");
  screenNow = screenTried = undefined;
  $("screenpair").hidden = true;
  screenShows("");
  return screenWatch();
}
async function screenConnect(said) {
  if (screenNow === "getting") return;
  const before = screenNow;
  screenTried = true;
  clearTimeout(screenPoll);
  screenShows("getting");
  try {
    await api("/api/screen", said);
  } catch (e) {
    screenShows(before);
    say(e.message);
  }
  await screenWatch();
}
$("screengo").onclick = () => screenConnect({});
$("screenread").onclick = () => open("https://developer.android.com/studio/terms", "_blank");
$("screenpair").onsubmit = e => {
  e.preventDefault();
  screenConnect({ code: $("screencode").value });
};
