// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: other people's agents, each with a key of its own ----
async function agents(r) {
  try {
    r ||= await api("/api/agents");
  } catch {
    return;
  }
  const ago = t =>
    !t
      ? "Never used"
      : "Last used " +
        new Date(t * 1000).toLocaleDateString(undefined, { month: "short", day: "numeric" });
  if (Array.isArray(r.here))
    $("agenthere").replaceChildren(
      ...r.here.map(h => {
        const n = h.id === "claude" ? "Claude Code" : h.label,
          b = el("button", "pill", `Set Up ${n}`);
        b.type = "button";
        b.onclick = () => newAgent(h.id, n);
        return b;
      }),
    );
  $("agents").hidden = !r.agents.length;
  stand("helpers", r.agents.length || "None");
  $("agents").replaceChildren(
    ...r.agents.map(a =>
      row(
        a.name,
        "Remove",
        async () => {
          $("agentkey").hidden = true;
          agents(await api("/api/agents", { remove: a.id }));
        },
        `${a.see ? "Can see and press buttons" : "Can play and pause"}. ${ago(a.seen)}`,
      ),
    ),
  );
}
const newAgent = async (into, name) => {
  say(into ? "Setting up on your Mac…" : "", true);
  try {
    const r = await api("/api/agents", { name, see: $("agentsee").checked, into });
    agents(r);
    $("agentform").hidden = true;
    $("agentkey").hidden = !r.key;
    if (r.key) {
      $("agentline").textContent =
        `claude mcp add --scope user --transport http couchpilot ${r.here} --header "Authorization: Bearer ${r.key}"`;
      $("agentelse").textContent = `From another computer on this Wi-Fi, use ${r.elsewhere}.`;
    }
    say(into ? `Done. New ${name} sessions on your Mac can now control the TV.` : "");
  } catch (e) {
    say(e.message);
  }
};
$("agentadd").onclick = () => {
  $("agentform").hidden = !$("agentform").hidden;
  $("agentkey").hidden = true;
  if (!$("agentform").hidden) $("agentname").focus();
};
$("agentform").onsubmit = e => {
  e.preventDefault();
  newAgent("", $("agentname").value.trim());
};
$("agentcopy").onclick = async () => {
  const t = $("agentline").textContent;
  try {
    await navigator.clipboard.writeText(t);
  } catch {
    getSelection().selectAllChildren($("agentline"));
    document.execCommand("copy");
  }
  say("Copied");
};
