// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: whose AI Spudnik flies with ----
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
        say(body.connect ? "Complete sign-in on your Mac" : "", true);
        try {
          brains(await api("/api/minds", body));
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
  try {
    brains(await api("/api/minds", { key: $("keyin").value }));
    $("keyin").value = "";
    $("keyform").hidden = true;
    say("Saved");
  } catch (x) {
    say(x.message);
  }
};
