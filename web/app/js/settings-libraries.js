// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: the media libraries, and signing in to them ----
async function libs(r) {
  try {
    r ||= await api("/api/libraries");
  } catch {
    return;
  }
  stand("library", r.libraries.length + !!r.archive || "None");
  $("libs").replaceChildren(
    ...r.libraries.map(l =>
      row(
        l.name,
        "Remove",
        async () => {
          shelved = 0;
          libs(await api("/api/libraries", { remove: l.id }));
        },
        `${l.kind === "plex" ? "Plex" : "Jellyfin"}, at ${l.url}`,
      ),
    ),
    row(
      "Internet Archive",
      r.archive ? "Turn Off" : "Turn On",
      async () => {
        shelved = 0;
        libs(await api("/api/libraries", { archive: !r.archive }));
      },
      "Free classic films from the Internet Archive",
    ),
  );
  if (r.near)
    $("near").replaceChildren(
      ...r.near.map(n => {
        const b = el("button", "pill", n.name);
        b.type = "button";
        b.onclick = () => {
          $("jellyat").value = n.url;
          $("jelly").requestSubmit();
        };
        return b;
      }),
    );
}
// Asks every two seconds whether they have said yes over there.
let watching = 0;
async function until(wait, done, trouble) {
  const me_ = ++watching;
  for (;;) {
    await new Promise(r => setTimeout(r, 2000));
    if (me_ !== watching) return; // also from another tab: they may be approving it right now
    try {
      const r = await api("/api/libraries", { wait });
      if (r.done) {
        shelved = 0;
        libs(r);
        return done();
      }
    } catch (e) {
      return trouble(e.message);
    }
  }
}
$("addjelly").onclick = () => {
  $("jelly").hidden = !$("jelly").hidden;
  $("jellysay").textContent = "";
};
$("usepass").onclick = () => {
  $("jellypass").hidden = !$("jellypass").hidden;
};
$("jelly").onsubmit = async e => {
  e.preventDefault();
  const jellyfin = $("jellyat").value.trim(),
    tell = t => ($("jellysay").textContent = t),
    ok = () => {
      $("jelly").hidden = true;
      $("jellyword").value = "";
      say("Connected. Browse your library in Search.");
    };
  if (!jellyfin) return $("jellyat").focus();
  tell("Connecting");
  try {
    if (!$("jellypass").hidden) {
      shelved = 0;
      libs(
        await api("/api/libraries", {
          jellyfin,
          name: $("jellyname").value.trim(),
          password: $("jellyword").value,
        }),
      );
      return ok();
    }
    const r = await api("/api/libraries", { jellyfin });
    tell(`Enter ${r.code} in Jellyfin under your profile picture → Quick Connect.`);
    until(r.wait, ok, tell);
  } catch (x) {
    tell(x.message + (x.hint ? ". " + x.hint : ""));
  }
};
$("addplex").onclick = async () => {
  const w = open("", "_blank");
  try {
    const r = await api("/api/libraries", { plex: true });
    w ? (w.location = r.open) : (location.href = r.open);
    say("Sign in to Plex, then return here.");
    until(r.wait, () => say("Connected. Browse your library in Search."), say);
  } catch (e) {
    w?.close();
    say(e.message);
  }
};
