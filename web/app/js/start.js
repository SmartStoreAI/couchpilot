// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- the four places, the buttons that only pass something on, and the start ----
const TABS = ["remote", "ask", "setup", "search"];
let from = "remote";
function tab(name) {
  if (name !== "remote" && $("tvs").asked && $("tvs").named) closeTVs(); // only looked
  if (name !== "search") from = name;
  else {
    const b = document.querySelector(`#tabs [data-tab=${from}]`);
    $("back").replaceChildren(b.querySelector("svg").cloneNode(true));
    $("back").setAttribute("aria-label", "Back to " + from);
  }
  $("app").classList.toggle("hunting", name === "search");
  if (name !== "search") $("find").blur();
  release();
  here = name;
  try {
    localStorage.tab = name;
  } catch {}
  TABS.forEach((t, i) => {
    $(t).hidden = t !== name;
    document
      .querySelector(`[data-tab=${t}]`)
      .setAttribute("aria-current", t === name ? "page" : "false");
    if (t === from) $("slide").style.translate = i * 100 + "%";
  });
  $("talk").hidden = name !== "ask";
  draw(now);
  dispatchEvent(new CustomEvent("tab", { detail: name }));
  if (name === "ask") api("/api/chat/wake", {}).catch(() => {});
  if (name === "remote") stock();
  if (name === "search") {
    load();
    rows();
  }
  if (name === "setup") {
    was = 0;
    page();
    places();
    ready();
    whoseCopy();
    brains();
    libs();
    agents();
    awayCard();
  }
  if (name === "ask") requestAnimationFrame(() => ($("ask").scrollTop = 1e9));
}
document.querySelectorAll("[data-tab]").forEach(b => (b.onclick = () => tab(b.dataset.tab)));
setTimeout(() => {
  let seen = 1;
  try {
    seen = localStorage.installSeen;
  } catch {}
  if (
    (IOS || DROID) &&
    !onHome &&
    !seen &&
    $("tvs").hidden &&
    $("missions").hidden &&
    !document.activeElement?.matches("input,textarea")
  )
    install();
}, 1500);
$("back").onclick = () => tab(from);
$("wipe").onclick = () => {
  $("find").value = "";
  find();
  $("find").focus();
};
document
  .querySelectorAll("[data-do]")
  .forEach(b => (b.onclick = () => run(...b.dataset.do.split(" "))));
for (const yes of [true, false])
  $(yes ? "asksyes" : "asksno").onclick = () => {
    tick();
    $("asks").hidden = true;
    api("/api/confirm", { id: $("asks").dataset.id, yes }).catch(e => say(e.message));
  };
$("carry").onclick = async () => {
  tick();
  say("Resuming…", true);
  try {
    await api("/api/carry", { on: true });
    say("");
  } catch (e) {
    say(e.message);
  }
};
$("unbroke").onclick = () => {
  $("broke").hidden = true;
  api("/api/carry", {});
};
$("toggle").onclick = $("small").onclick = () => run(now.state === "paused" ? "resume" : "pause");
$("subs").onclick = () => {
  if (now.tracks?.length < 2) return run("subs", now.track ? "off" : "on");
  languages();
  $("words").showModal();
};
$("seek").oninput = e => {
  held = Date.now() + 8000;
  $("pos").textContent = clock(e.target.value);
  fill(e.target);
};
$("seek").onchange = e => run("seek", String(Math.min(e.target.value, now.duration - 1)));
$("find").oninput = find;
$("find").onkeydown = e => {
  if (e.key === "Enter") {
    e.preventDefault();
    $("find").blur();
  }
};
document.addEventListener("visibilitychange", () => {
  if (!document.hidden) {
    follow();
    load();
  }
});
chips();
show();
follow();
load();
tab(TABS.includes(localStorage.tab) ? localStorage.tab : "remote");
poll();
