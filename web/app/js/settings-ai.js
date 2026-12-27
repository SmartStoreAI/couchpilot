// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: whose AI Spudnik flies with ----
let mindPoll;
// Somebody signs in at the Mac: see when it is done, and say so.
function mindWatch(m, until = Date.now() + 15 * 60000) {
  clearTimeout(mindPoll);
  mindPoll = setTimeout(async () => {
    if (Date.now() > until) return;
    try {
      const r = await api("/api/minds"),
        now_ = r.minds.find(x => x.id === m.id);
      brains(r);
      if (now_?.state === "ready") {
        ready(true);
        return say(
          now_.on
            ? `${m.label} is connected`
            : `${m.label} is connected. Tap Use to give it to Spudnik.`,
        );
      }
    } catch {}
    mindWatch(m, until);
  }, 3000);
}
async function brains(r) {
  try {
    r ||= await api("/api/minds");
  } catch {
    return;
  }
  const NOTE = { claude: "By Anthropic · Recommended" };
  {
    const m = r.minds.find(m => m.on && m.state === "ready");
    stand("brain", m ? m.label : "None", !m);
  }
  $("minds").replaceChildren(
    ...r.minds.map(m => {
      const go = async body => {
        try {
          brains(await api("/api/minds", body));
          if (body.connect) {
            say(`Terminal is open on your Mac. Sign in to ${m.label} there.`);
            mindWatch(m);
          }
          body.use && say(`Spudnik is now using ${m.label}`);
        } catch (e) {
          say(e.message);
        }
      };
      const li = row(
        m.label,
        m.on && m.state === "ready" ? "Active" : m.state === "ready" ? "Use" : "Connect",
        () => (m.state === "ready" ? m.on || go({ use: m.id }) : go({ connect: m.id })),
        [
          m.state === "missing"
            ? "Installs on your Mac and opens sign-in"
            : m.state === "signed_out"
              ? "Sign in on your Mac"
              : m.key
                ? "Using your API key"
                : NOTE[m.id] || `By ${m.maker}`,
        ].join(""),
      );
      if (m.on && m.state === "ready") {
        const on = el("em", "is", "Active");
        on.insertAdjacentHTML(
          "afterbegin",
          '<svg viewBox="0 0 24 24"><path d="M5 12.500l4.500 4.500L19 7.500"/></svg>',
        );
        li.querySelector("button").replaceWith(on);
      }
      return li;
    }),
  );
  $("keyadd").textContent = r.minds[0].key ? "Remove API Key" : "Use an Anthropic Key";
  $("keyadd").had = r.minds[0].key;
}
$("keyadd").onclick = async () => {
  if ($("keyadd").had) return brains(await api("/api/minds", { key: "" }));
  $("keyform").hidden = !$("keyform").hidden;
  $("keyin").focus();
};
$("keyform").onsubmit = async e => {
  e.preventDefault();
  if (!$("keyin").value.trim()) return $("keyin").focus();
  try {
    brains(await api("/api/minds", { key: $("keyin").value }));
    $("keyin").value = "";
    $("keyform").hidden = true;
    say("Saved");
  } catch (x) {
    say(x.message);
  }
};
