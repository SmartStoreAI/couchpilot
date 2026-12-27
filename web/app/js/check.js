// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- a site checks that a person is visiting: the page as it is on the Mac, for the person's own tap ----
const ON_THE_MAC = navigator.userAgent.includes("CouchPilotMac");
let checkHost, checkPut;
function checks(waits) {
  if (waits?.host === checkHost) return;
  checkHost = waits?.host;
  if (!waits) {
    $("check").close();
    say("");
  } else if (ON_THE_MAC)
    say(waits.label, true); // its window is right there
  else {
    $("checkname").textContent = waits.host;
    checkSeen();
    $("check").showModal();
  }
}
async function checkSeen() {
  clearTimeout(checkPut);
  if (!checkHost) return;
  const i = new Image();
  i.src = "/api/check?at=" + Date.now();
  await i.decode().then(
    () => ($("checkview").firstElementChild.src = i.src),
    () => {},
  );
  checkPut = setTimeout(checkSeen, 700);
}
$("checkview").onclick = e => {
  const r = $("checkview").firstElementChild.getBoundingClientRect();
  if (!e.detail) return; // a key says nothing about where
  tick();
  const dot = el("i");
  dot.style.left = e.clientX - r.left + "px";
  dot.style.top = e.clientY - r.top + "px";
  $("checkview").append(dot);
  setTimeout(() => dot.remove(), 600);
  api("/api/check", {
    x: (e.clientX - r.left) / r.width,
    y: (e.clientY - r.top) / r.height,
  }).catch(x => say(x.message));
};
$("checkleave").onclick = () => {
  $("check").close();
  api("/api/check", { leave: true }).catch(() => {});
};
