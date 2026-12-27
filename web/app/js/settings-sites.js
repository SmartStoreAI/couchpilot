// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: websites, what Spudnik remembers, and the devices let in ----
let ownBrowser = false, // can the Mac app open sites by itself?
  inChrome = false; // and is Chrome there to bring a sign-in from?
async function places(r) {
  try {
    r ||= await api("/api/sites");
  } catch {
    return;
  }
  stand("tv", $("name").textContent);
  stand("sites", r.sites.length || "None");
  stand("memory", r.taste.length || "None");
  if ("extension" in r) {
    ownBrowser = r.browser;
    inChrome = r.extension;
    const without = ownBrowser ? "Optional" : "Not Connected";
    stand("chrome", r.extension ? "Connected" : without, !r.extension && !ownBrowser);
  }
  const send = body => async () => places(await api("/api/sites", body));
  $("places").replaceChildren(
    ...(r.sites.length
      ? r.sites.flatMap(s => [
          place(s, send),
          ...(s.note ? [row("Site Note", "Clear", send({ unnote: s.host }), s.note)] : []),
        ])
      : [el("li", "item t2", "No websites added yet.")]),
  );
  $("taste").replaceChildren(
    ...(r.taste.length
      ? r.taste.map(t => row(t, "Remove", send({ forget: t })))
      : [el("li", "item t2", "No preferences saved yet. Tell Spudnik what you like.")]),
  );
  if (r.devices) devices(r.devices);
  paid(r);
  if ("extension" in r)
    $("ext").textContent =
      r.extension || ownBrowser
        ? ""
        : "CouchPilot isn't open on your Mac. Open it to use websites.";
}
function place(s, send) {
  const li = row(s.host, "Remove", send({ remove: s.host }), s.signed_in ? "Signed in" : "");
  if (!ownBrowser) return li;
  const pill = (name, press) => {
    const b = el("button", "pill", name);
    b.setAttribute("aria-label", `${name} ${s.host}`);
    b.onclick = async () => {
      b.disabled = true;
      await press().catch(x => say(x.message));
      b.disabled = false;
    };
    return b;
  };
  const there = async () => {
    await send({ sign_in: s.host })();
    say("Sign in on your Mac, then close the window there.", true);
  };
  const brought = async () => {
    await send({ sign_in: s.host, from_chrome: true })();
    say(`Signed in to ${s.host}`, true);
  };
  const how = async () => {
    const both = el("div", "item ways");
    both.append(pill("Use Chrome Sign-In", brought), pill("Email & Password", there));
    li.append(both);
    first.remove();
  };
  const first = s.signed_in
    ? pill("Sign Out", send({ sign_out: s.host }))
    : pill("Sign In", inChrome ? how : there);
  li.querySelector(".pill").before(first);
  return li;
}
function devices(list) {
  stand("who", list.length);
  $("devices").replaceChildren(
    ...list.map(d =>
      row(
        d.name,
        "Remove",
        async () => {
          devices((await api("/api/devices", { remove: d.id })).devices);
          if (d.me) location.reload();
        },
        (d.me ? "This device · Added " : "Added ") + d.added,
      ),
    ),
  );
}
$("add").onsubmit = async e => {
  e.preventDefault();
  const add = $("addr").value.trim();
  if (!add) return;
  try {
    await places(await api("/api/sites", { add }));
    $("addr").value = "";
  } catch (x) {
    say(x.message);
  }
};
