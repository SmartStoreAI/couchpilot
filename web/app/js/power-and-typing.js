// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- power, and typing on the TV ----
$("power").onclick = async () => {
  tick();
  if (!away && $("where").textContent !== "Off") {
    key("power");
    return say("Turning TV off…");
  }
  if ($("power").busy) return;
  $("power").busy = true;
  $("deaf").hidden = true;
  say("Waking TV…", true);
  try {
    const r = await api("/api/wake", {});
    say(r.on ? "TV is on" : "");
    $("deaf").hidden = r.on;
  } catch (e) {
    say(e.message);
  } finally {
    $("power").busy = false;
  }
};
$("deafok").onclick = () => {
  $("deaf").hidden = true;
};
$("type").onclick = () => {
  $("typer").hidden = !$("typer").hidden;
  if (!$("typer").hidden) $("typed").focus();
};
$("typer").onsubmit = async e => {
  e.preventDefault();
  const text = $("typed").value;
  if (!text) return;
  try {
    await api("/api/text", { text });
    $("typed").value = "";
    $("typer").hidden = true;
  } catch (x) {
    say(x.message);
  }
};
