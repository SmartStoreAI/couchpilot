// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- what is on the TV: asked of the Mac once a second, and drawn ----
const active = () => ["playing", "paused", "buffering"].includes(now.state);
const fill = r => r.style.setProperty("--p", (r.max > 0 ? (r.value / r.max) * 100 : 0) + "%");
function draw(s) {
  const changed = s.file !== now.file || s.state !== now.state;
  now = { ...now, ...s };
  $("now").hidden = decked || !active() || here === "setup" || here === "search";
  $("now").classList.toggle("slim", here !== "remote");
  sceneNow(s);
  titled(s.title || "Video");
  if ($("about").open) active() ? about() : $("about").close();
  explains();
  $("subs").hidden = !s.subs;
  $("subs").classList.toggle("off", !s.track);
  const several = s.tracks?.length > 1;
  $("subs").setAttribute(
    "aria-label",
    several ? "Subtitles" : s.track ? "Hide Subtitles" : "Show Subtitles",
  );
  several
    ? $("subs").setAttribute("aria-haspopup", "dialog")
    : $("subs").removeAttribute("aria-haspopup");
  if ($("words").open) several ? languages() : $("words").close();
  $("next").disabled = !now.next;
  for (const b of [$("toggle"), $("small")]) {
    b.setAttribute("aria-label", s.state === "paused" ? "Play" : "Pause");
    b.querySelector("path").setAttribute("d", s.state === "paused" ? PLAY : PAUSE);
  }
  loud(s);
  if (Date.now() > held) {
    $("seek").max = s.duration || 1;
    $("seek").value = s.position || 0;
    $("seek").disabled = !s.duration;
    $("pos").textContent = clock(s.position);
    fill($("seek"));
  }
  $("len").textContent = s.duration ? clock(s.duration) : "Live";
  if (changed) {
    chips();
    files();
  }
}
async function act(path, body, wait) {
  if (busy) return;
  busy = true;
  say(wait || "", true);
  try {
    const r = await api(path, body);
    if (r.tv) draw(r.tv);
    say("");
    return true;
  } catch (e) {
    say(e.message);
  } finally {
    held = 0;
    busy = false;
  }
}
async function run(...args) {
  await act(
    "/api/do",
    { args },
    args[0] === "play" ? "Starting on TV…" : args[0] === "next" ? "Loading next episode…" : "",
  );
  if (["play", "stop", "next"].includes(args[0])) {
    load();
    setTimeout(stock, 1500);
  }
}
// The languages its subtitles come in. One more press on a language, and they are off.
function languages() {
  const rows = ["Off", ...now.tracks],
    on = now.track || "Off",
    list = $("wordslist");
  if (list.dataset.rows !== rows.join("|")) {
    list.dataset.rows = rows.join("|");
    list.replaceChildren(
      ...rows.map(name => {
        const b = document.createElement("button");
        b.textContent = name;
        b.setAttribute("role", "radio");
        b.onclick = () => run("subs", name === "Off" ? "off" : name);
        return b;
      }),
    );
  }
  for (const b of list.children) b.setAttribute("aria-checked", b.textContent === on);
}
$("wordsclose").onclick = () => $("words").close();
$("words").onclick = e => {
  if (e.target === $("words") && e.clientY < $("words").getBoundingClientRect().top)
    $("words").close();
};
const NAMES = {
  "com.netflix.ninja": "Netflix",
  "com.google.android.youtube.tv": "YouTube",
  "com.disney.disneyplus": "Disney+",
  "com.hulu.livingroomplus": "Hulu",
  "com.amazon.amazonvideo.livingroom": "Prime Video",
  "com.wbd.stream": "Max",
  "com.tubitv": "Tubi",
  "com.google.android.apps.tv.launcherx": "Home Screen",
  "com.android.tv.settings": "Settings",
};
let joined = 0,
  decked = false;
const deck = body => {
  tick();
  api("/api/deck", body).catch(e => say(e.message));
};
$("deckback").onclick = () => deck({ step: -1 });
$("decknext").onclick = () => deck({ step: 1 });
$("deckstop").onclick = () => {
  $("deck").hidden = true;
  deck({ stop: true });
};
$("deckauto").onclick = () =>
  deck({ auto: $("deckauto").getAttribute("aria-pressed") === "true" ? 0 : 6 });
const fromMac = async () => {
  say("Checking what's open on your Mac…", true);
  try {
    say((await api("/api/send", {})).said);
  } catch (e) {
    say(e.message);
  }
};
// A frame of what is playing, behind its controls: a new one every quarter of a minute, and only while somebody looks at it.
let sceneOf = "",
  sceneAt = 0;
function sceneNow(s) {
  if (s.title !== sceneOf) {
    sceneOf = s.title;
    sceneAt = 0;
    $("now").classList.remove("seen");
  }
  if ((here !== "remote" && here !== "ask") || document.hidden || Date.now() - sceneAt < 15000)
    return;
  sceneAt = Date.now();
  const i = new Image(),
    of = sceneOf;
  i.onload = () => {
    if (of === sceneOf) {
      $("scene").src = $("explain").querySelector("img").src = i.src;
      $("now").classList.add("seen");
    }
  };
  i.src = "/api/still?at=" + Math.floor(s.position || 0);
}
async function poll() {
  if (!busy && !document.hidden)
    try {
      const r = await api("/api/state"),
        k = r.remote || {};
      $("name").textContent = r.name || "CouchPilot";
      $("tvs").named = r.name;
      if (!r.name) {
        $("where").textContent = "No TV selected";
        if ($("tvs").hidden) chooseTV();
        return void setTimeout(poll, 2000);
      }
      $("tvs").hidden ||= !$("tvs").asked;
      away = !r.tv && !k.connected;
      const on = r.tv && active() ? "" : NAMES[k.app] || "";
      $("where").textContent =
        away || k.on === false
          ? "Off"
          : r.timer
            ? `Sleep timer: ${r.timer} min`
            : on
              ? on
              : r.tv?.state === "other_app"
                ? r.tv.app
                : "On";
      if (r.missions) missionNews(r.missions);
      if (r.joined && r.joined.at !== joined) {
        joined = r.joined.at;
        say(`${r.joined.name} joined. Don't recognize it? Remove it in Settings.`);
        if (opened === "who") {
          $("letin").hidden = true; // its code is used up
          places();
        }
      }
      if (!$("tvs").hidden) $("link").hidden = $("pad").hidden = true;
      else {
        $("link").hidden = k.paired !== false;
        $("pad").hidden = k.paired === false && !k.connected;
      }
      if (r.asks?.chat && here === "ask") r.asks = null; // it stands in the chat already
      $("asks").hidden = !r.asks;
      checks(r.on_mac);
      if (r.asks && r.asks.id !== $("asks").dataset.id) {
        $("asks").dataset.id = r.asks.id;
        $("askswhat").textContent = r.asks.label;
        tick();
      }
      decked = !!r.deck;
      $("deck").hidden = !decked;
      if (decked) {
        $("decktitle").textContent = r.deck.title;
        $("deckat").textContent = `${r.deck.at} of ${r.deck.of}`;
        $("deckauto").setAttribute("aria-pressed", r.deck.auto > 0);
      }
      $("broke").hidden = !r.broke;
      if (r.broke) {
        $("broketitle").textContent = r.broke.title;
        $("brokeat").textContent = r.broke.position
          ? `Stopped at ${clock(r.broke.position)}`
          : "Failed to start";
      }
      if (r.tv) draw(r.tv);
      else draw({ state: "idle", volume: null, rev: "off" });
      if ($("say").dataset.poll) {
        say("");
        delete $("say").dataset.poll;
      }
    } catch (e) {
      $("where").textContent = "Not connected";
      if (!$("say").dataset.poll || $("say").hidden) {
        say(e.message, true);
        $("say").dataset.poll = 1;
      }
    }
  setTimeout(poll, 1000);
}
