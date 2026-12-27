// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- live captions, over the whole screen ----
// The captions keep their own clock between answers, so a line turns up when it is said.
let cap = null,
  capAt = 0,
  capTimer;
function captionsOn() {
  $("captions").hidden = false;
  closeMissions();
  clearInterval(capTimer);
  let n = 0;
  const ask_ = async () => {
    try {
      cap = await api("/api/captions");
      capAt = Date.now();
    } catch (e) {
      cap = { lines: [], trouble: e.message };
    }
  };
  ask_();
  capTimer = setInterval(() => {
    if (n++ % 5 === 4 && !document.hidden) ask_();
    lines();
  }, 200);
}
function lines() {
  if (!cap) return;
  const t = cap.position + (now.state === "playing" ? (Date.now() - capAt) / 1000 : 0),
    past = cap.lines.filter(l => l[0] <= t + 0.3).slice(-3);
  $("capnote").textContent =
    cap.trouble || (cap.ready ? `Translating to ${cap.language}` : "Listening ahead (~10s)…");
  const key_ = JSON.stringify(past);
  if (key_ === $("caplines").key) return;
  $("caplines").key = key_;
  $("caplines").replaceChildren(
    ...past.map((l, i) => {
      const p = el("p", i === past.length - 1 ? "on" : "", l[1]);
      if (i === past.length - 1 && l[2] !== l[1]) p.append(el("small", "", l[2]));
      return p;
    }),
  );
}
$("capoff").onclick = () => {
  clearInterval(capTimer);
  $("captions").hidden = true;
  command("captions", { on: false });
};
