// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- which TV ----
async function chooseTV(asked) {
  tab("remote");
  const box = $("tvs");
  box.hidden = false;
  box.asked = asked;
  $("pad").hidden = $("link").hidden = true;
  $("tvnote").textContent = "Looking on your Wi-Fi";
  $("tvlist").replaceChildren();
  let list = [];
  try {
    list = (await api("/api/tvs")).tvs;
  } catch (e) {
    $("tvnote").textContent = e.message;
    return;
  }
  $("tvnote").textContent = list.length
    ? "Select a TV that's powered on with Google Cast built in."
    : "No TVs found. Make sure your TV is on and on the same Wi-Fi.";
  $("tvcancel").hidden = !asked || !$("tvs").named;
  $("tvlist").replaceChildren(
    ...(list.length ? list : [{ name: "Scan Again" }]).map(t => {
      const li = el("li"),
        b = el("button", "item"),
        s = el("span");
      s.append(
        el("b", "", t.name),
        el("span", "t13 t2", [t.chosen && "In use", t.model].filter(Boolean).join(" · ")),
      );
      b.append(s);
      b.onclick = async () => {
        if (!list.length) return chooseTV(asked);
        say(`Connecting to ${t.name}…`, true);
        try {
          await api("/api/tvs", { name: t.name });
          closeTVs();
          say("");
        } catch (e) {
          say(e.message);
        }
      };
      li.append(b);
      return li;
    }),
  );
}
function closeTVs() {
  $("tvs").asked = false;
  $("tvs").hidden = true;
  $("pad").hidden = false;
}
$("tvcancel").onclick = closeTVs;
