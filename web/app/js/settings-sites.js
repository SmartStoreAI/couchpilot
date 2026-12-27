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
      ? r.sites.map(s => {
          const li = place(s, send);
          li.append(siteNote(s, send));
          return li;
        })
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
let signPoll;
// Somebody signs in at the Mac: this page shows it as soon as their window is closed.
function signWatch(s, until = Date.now() + 10 * 60000) {
  clearTimeout(signPoll);
  signPoll = setTimeout(async () => {
    if (Date.now() > until || opened !== "sites") return;
    const r = await api("/api/sites").catch(() => null),
      at = r?.sites.find(x => x.host === s.host);
    if (!at?.signed_in) return signWatch(s, until);
    if (!document.querySelector(".note form")) places(r);
    say(`Signed in to ${s.host}`);
  }, 3000);
}
// What Spudnik should know about the site, tucked under it. He writes one himself; what the person wrote, he leaves.
function siteNote(s, send) {
  const box = el("div", "note"),
    shown = () => {
      const b = el("button", s.note ? "" : "none");
      b.innerHTML =
        '<svg viewBox="0 0 24 24"><path d="M4.500 19.500l1-4L16.300 4.700a1.600 1.600 0 0 1 2.300 0l.7.7a1.600 1.600 0 0 1 0 2.300L8.500 18.500z"/></svg>';
      b.append(el("span", "", s.note || "Add a note for Spudnik"));
      b.setAttribute(
        "aria-label",
        s.note ? `Edit note for ${s.host}: ${s.note}` : `Add a note for ${s.host}`,
      );
      b.onclick = () => {
        tick();
        write();
      };
      box.replaceChildren(b);
      return b;
    },
    write = () => {
      const f = el("form"),
        t = el("textarea", "field"),
        line = el("div", "line"),
        save = el("button", "pill ink", "Save"),
        no = el("button", "pill", "Cancel");
      t.maxLength = 300;
      t.rows = 3;
      t.value = s.note || "";
      t.placeholder = "Use server 2. Search is at /search?q=";
      t.setAttribute("aria-label", "Note for " + s.host);
      no.type = "button";
      no.onclick = () => shown().focus();
      f.onsubmit = async e => {
        e.preventDefault();
        save.disabled = true;
        await send({ note: s.host, text: t.value })().catch(x => {
          say(x.message);
          save.disabled = false;
        });
      };
      line.append(save, no);
      f.append(t, line);
      box.replaceChildren(f);
      t.focus();
      t.setSelectionRange(t.value.length, t.value.length);
    };
  shown();
  return box;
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
    say("A window is open on your Mac. Sign in there, then close it.");
    signWatch(s);
  };
  const brought = async () => {
    await send({ sign_in: s.host, from_chrome: true })();
    say(`Signed in to ${s.host}`);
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
        async e => {
          if (d.me && !e.target.sure) {
            e.target.sure = true; // this very phone: it would have to be paired again
            return (e.target.textContent = "Sign Out?");
          }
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
