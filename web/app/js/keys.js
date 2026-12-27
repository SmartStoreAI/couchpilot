// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- keys: sent in order, one request at a time, so a fast swipe arrives as it was made ----
const waiting = [];
let sending = false;
async function key(k) {
  if (typeof k !== "string" || waiting.length < 6) waiting.push(k);
  if (sending) return;
  sending = true;
  while (waiting.length)
    try {
      if (typeof waiting[0] !== "string") {
        await api("/api/hold", waiting.shift());
        continue;
      }
      const upto = waiting.findIndex(w => typeof w !== "string");
      await api("/api/keys", { keys: waiting.splice(0, upto < 0 ? waiting.length : upto) });
    } catch (e) {
      waiting.splice(0, waiting.length, ...waiting.filter(w => w.down === false));
      say(e.message);
    }
  sending = false;
}
const hold = (k, down) => key({ key: k, down }); // in the same line as the keys, so a release never overtakes its press
// One finger works the remote at a time, and whatever ends the page's hold on it ends the press.
const letGo = [];
const release = () => letGo.forEach(f => f());
for (const what of ["pagehide", "blur"]) addEventListener(what, release);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) release();
});
