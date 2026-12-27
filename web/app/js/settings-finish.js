// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: what is left of Finish Setup ----
async function ready(quiet) {
  let r;
  try {
    r = await api("/api/ready");
  } catch {
    return;
  }
  if (mindless !== (r.mind !== "ready")) {
    mindless = !mindless;
    if (!talk.messages.length) show();
  }
  const steps = [
      ["tv", "Select your TV", "Make sure your TV is turned on", () => chooseTV(true)],
      [
        "remote",
        "Pair your remote",
        "Enter the one-time code shown on your TV",
        () => {
          tab("remote");
          $("link").hidden = false;
        },
      ],
      [
        "phone",
        "Pair your phone",
        "Scan the QR code with your camera",
        () => {
          page("who");
          showCode();
        },
      ],
      ["mind", "Connect Spudnik's AI", "Use Claude, Codex, or Antigravity", () => page("brain")],
      [
        "chrome",
        "Install Chrome extension",
        "Enable Developer mode in Chrome and load the folder",
        chromeButton,
      ],
      [
        "screen",
        "Turn on Screen Access",
        "Optional. Lets Spudnik see your TV's screen",
        screenAccess,
      ],
    ],
    ok = k => (k === "mind" ? r.mind === "ready" : !!r[k]),
    waiting = steps.filter(([k]) => !ok(k)).length,
    left = steps.filter(([k]) => !ok(k) && k !== "screen").length; // that one is optional
  const t = document.querySelector("[data-tab=setup]");
  t.querySelector(".dot")?.remove();
  if (left) t.append(el("i", "dot", left));
  $("getready").hidden = !waiting || !!opened;
  $("getready").left = waiting;
  stand("screen", r.screen ? "On" : "Off", !r.screen);
  if (quiet) return;
  $("readynote").textContent =
    !ok("tv") || !ok("remote")
      ? "Select and pair your TV to start using the remote."
      : left > 1
        ? `${left} steps left`
        : left
          ? "1 step left"
          : "Optional";
  $("readylist").replaceChildren(
    ...steps
      .filter(([k]) => !ok(k))
      .map(([k, name, how, go]) => {
        const li = el("li"),
          d = el("div", "item"),
          mark = el("i", ok(k) ? "done_" : "todo"),
          s = el("span");
        if (ok(k))
          mark.innerHTML =
            '<svg viewBox="0 0 24 24"><path d="M5 12.500l4.500 4.500L19 7.500"/></svg>';
        s.append(el("b", "", name));
        if (!ok(k)) s.append(el("span", "t13 t2", how));
        d.append(mark, s);
        if (!ok(k)) {
          const b = el(
            "button",
            "pill",
            k === "chrome"
              ? "Show Me"
              : k === "screen"
                ? "Set Up"
                : k === "mind"
                  ? "Choose"
                  : "Start",
          );
          b.onclick = async () => {
            try {
              await go();
            } catch (e) {
              say(e.message);
            }
          };
          d.append(b);
        }
        li.append(d);
        return li;
      }),
  );
}
setTimeout(() => ready(true), 2500);
