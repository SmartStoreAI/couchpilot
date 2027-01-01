// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
import { PORT, KEY } from "./config.local.js";
const $ = id => document.getElementById(id),
  say = (t, bad) => {
    $("say").textContent = t;
    $("say").classList.toggle("bad", !!bad);
  };
const clock = s => {
  const h = Math.floor(s / 3600),
    m = Math.floor(s / 60) % 60;
  return (
    (h ? h + ":" + String(m).padStart(2, 0) : m) + ":" + String(Math.floor(s % 60)).padStart(2, 0)
  );
};

async function api(path, body) {
  let r;
  try {
    r = await fetch(`http://127.0.0.1:${PORT}${path}`, {
      method: body ? "POST" : "GET",
      headers: { "X-Key": KEY, "X-TV": "1", ...(body && { "Content-Type": "application/json" }) },
      body: body && JSON.stringify(body),
    });
  } catch {
    throw new Error("CouchPilot isn't running on your Mac.");
  }
  const j = await r.json();
  if (j.error) {
    const said = [j.error.message, j.error.hint].filter(Boolean).join(". ");
    throw Object.assign(new Error(said), { code: j.error.code });
  }
  return j;
}
const PLAY =
    "M8 5.200v13.600a.9.9 0 0 0 1.400.750l10.200-6.800a.9.9 0 0 0 0-1.500L9.400 4.450A.9.9 0 0 0 8 5.200z",
  PAUSE = "M7 5h3.500v14H7zM13.500 5H17v14h-3.500z";
let held = 0;
const fill = () =>
  $("seek").style.setProperty("--p", ($("seek").value / $("seek").max) * 100 + "%");
function keys(tv) {
  const on = !!tv && ["playing", "paused", "buffering"].includes(tv.state);
  $("now").hidden = !on;
  if (!on) return;
  $("title2").textContent = tv.title || "Video";
  $("len").textContent = tv.duration ? clock(tv.duration) : "Live";
  $("seek").disabled = !tv.duration;
  if ("next" in tv) $("next").disabled = !tv.next;
  if (Date.now() > held) {
    $("seek").max = tv.duration || 1;
    $("seek").value = tv.position || 0;
    $("pos").textContent = clock(tv.position || 0);
    fill();
  }
  $("toggle").setAttribute("aria-label", tv.state === "paused" ? "Play" : "Pause");
  $("toggle")
    .querySelector("path")
    .setAttribute("d", tv.state === "paused" ? PLAY : PAUSE);
  $("toggle").onclick = () => run(tv.state === "paused" ? "resume" : "pause");
}
async function run(...args) {
  try {
    keys((await api("/api/do", { args })).tv);
    held = 0;
  } catch (e) {
    say(e.message, true);
  }
}
document
  .querySelectorAll("[data-do]")
  .forEach(b => (b.onclick = () => run(...b.dataset.do.split(" "))));
$("seek").oninput = e => {
  held = Date.now() + 8000;
  $("pos").textContent = clock(e.target.value);
  fill();
};
$("seek").onchange = e => run("seek", String(Math.floor(e.target.value)));
$("open").onclick = async () => {
  try {
    await api("/api/mac", { open: "app" });
    close();
  } catch (e) {
    say(e.message, true);
  }
};
async function look() {
  try {
    const r = await api("/api/state");
    $("tv").textContent = r.name || "CouchPilot";
    $("where").textContent = !r.name
      ? "No TV selected"
      : (!r.tv && !r.remote?.connected) || r.remote?.on === false
        ? "Off"
        : "On";
    keys(r.tv);
  } catch (e) {
    $("where").textContent = "Not connected";
  }
  setTimeout(look, 2000);
}

// The biggest video on the page: where it is up to, and a way to pause it.
const inPage = (tab, func) =>
  chrome.scripting
    .executeScript({ target: { tabId: tab.id, allFrames: true }, func })
    .then(r => r.map(x => x.result).filter(Boolean))
    .catch(() => []);
const biggest = () => {
  const v = [...document.querySelectorAll("video")].sort(
    (a, b) => b.clientWidth * b.clientHeight - a.clientWidth * a.clientHeight,
  )[0];
  return (
    v && {
      at: v.currentTime,
      area: v.clientWidth * v.clientHeight,
      length: isFinite(v.duration) ? v.duration : 0,
    }
  );
};
const pauseAll = () => {
  document.querySelectorAll("video").forEach(v => v.pause());
};

const lock = on =>
  document.querySelectorAll("#found button, #more button").forEach(b => (b.disabled = on));
async function put(button, go) {
  lock(true);
  button.classList.add("busy");
  say("");
  try {
    const r = await go();
    await inPage(tab, pauseAll);
    $("found").replaceChildren();
    $("more").hidden = true;
    if (r.tv) {
      keys(r.tv);
      $("here").hidden = !$("now").hidden;
    }
    say(r.said || "Playing on TV");
  } catch (e) {
    say(e.message, true);
    lock(false);
  }
  button.classList.remove("busy");
}
const main = (text, go) => {
  const b = document.createElement("button");
  b.className = "go";
  b.innerHTML = `<svg class="f" viewBox="0 0 24 24"><path d="${PLAY}"/></svg>`;
  b.append(text);
  b.onclick = () => put(b, go);
  $("found").append(b);
};

// The subtitles the page has as files of their own, as far as they fit in one message; the Mac fetches the rest.
const words = async () => {
  const target = { tabId: tab.id, allFrames: true };
  let room = 250000;
  try {
    await chrome.scripting.executeScript({ target, files: ["hands.js"] });
    const found = (
      await chrome.scripting.executeScript({ target, func: () => couchHands.words() })
    ).flatMap(x => x.result || []);
    const texts = await Promise.all(
      found.map(one =>
        chrome.scripting
          .executeScript({
            target,
            func: (frame, url) => couchHands.text(frame, url),
            args: [one.frame, one.url],
          })
          .then(r => r.map(x => x.result).find(Boolean)),
      ),
    );
    return found.map((one, n) => {
      const fits = texts[n] && (room -= texts[n].length) > 0;
      return fits ? { ...one, text: texts[n] } : one;
    });
  } catch {
    return [];
  }
};
// For a video whose address is not to be had, the Mac opens the page itself and plays it for the TV.
const byPage = () => api("/api/page", { url: tab.url, title: tab.title, at: video?.at });
const playPage = () => {
  main("Play on TV", byPage);
  later({ do: "page", url: tab.url, title: tab.title });
};
const REFUSED = ["site_unreachable", "own_player", "not_a_video", "tv_rejected"];

// CouchPilot was updated, and Chrome still runs the extension from before.
const fresh = await fetch(chrome.runtime.getURL("manifest.json")).then(r => r.json());
const busy = Object.keys((await chrome.storage.session.get("mine")).mine || {}).length; // a video may come from here
if (fresh.version !== chrome.runtime.getManifest().version && !busy) chrome.runtime.reload();

// Later, after what is on. The page's own video is left alone.
const later = body => {
  const b = document.createElement("button"),
    t = document.createElement("span");
  b.className = "also";
  b.innerHTML = '<svg viewBox="0 0 24 24"><path d="M12 5.500v13M5.500 12h13"/></svg>';
  t.textContent = "Add to Playlist";
  b.append(t);
  b.onclick = async () => {
    if (b.dataset.done) return;
    b.dataset.done = 1;
    try {
      const r = await api("/api/playlist", body);
      b.querySelector("path").setAttribute("d", "M5 12.500l4.500 4.500L19 7.500");
      t.textContent = r.count > 1 ? `Added, ${r.count} in the playlist` : "Added to playlist";
    } catch (e) {
      say(e.message, true);
      delete b.dataset.done;
    }
  };
  $("found").append(b);
};

const want = new URLSearchParams(location.search).get("tab"); // the tests open this page as a tab
const tab = want
  ? await chrome.tabs.get(+want)
  : (await chrome.tabs.query({ active: true, currentWindow: true }))[0];
const host = (() => {
  try {
    return new URL(tab.url).hostname.replace(/^www\./, "");
  } catch {
    return "";
  }
})();
$("title").textContent = tab.title || "CouchPilot TV";
$("about").textContent = host;
look();
const id = "t" + tab.id,
  streams = (await chrome.storage.session.get(id))[id] || [];
const video = (await inPage(tab, biggest)).sort((a, b) => b.area - a.area)[0];
// YouTube and the streaming services open in the TV's own app, where that app can play the title.
const APPS =
  /(^|\.)(youtube|netflix|disneyplus|primevideo|hulu|max|hbomax|tubitv|crunchyroll)\.com$|^youtu\.be$|(^|\.)amazon\.com$/;
if (APPS.test(host) && (!/amazon/.test(host) || tab.url.includes("/video/"))) {
  if (new URL(tab.url).pathname.length > 5) {
    say("");
    main("Open on TV", () => api("/api/send", { url: tab.url, at: video?.at }));
    if (/youtu/.test(host))
      later({
        do: "add",
        items: [{ video: tab.url, title: tab.title.replace(/ - YouTube$/, "") }],
      });
  } else say("Open a video or title first.");
} else if (!streams.length) {
  if (video) {
    say("");
    playPage();
  } else say("No video found. Start playing the video first, then try again.");
} else
  try {
    const looked = (await api("/api/inspect", { streams })).items.map((x, i) => ({
      ...streams[i],
      ...x,
    }));
    // A full playlist names its versions, and the page's player asks for those too: they are one video.
    const parts = new Set(looked.flatMap(s => s.parts || [])),
      whole = looked.filter(s => !s.error && !parts.has(s.url));
    const good = whole.some(s => s.kind === "hls") ? whole.filter(s => s.kind === "hls") : whole;
    // The page's main video: same length as the player shows, then a full playlist, then the sharpest.
    const off = s => (video?.length && s.duration ? Math.abs(s.duration - video.length) > 5 : 1);
    good.sort(
      (a, b) =>
        off(a) - off(b) ||
        (b.duration || 0) - (a.duration || 0) ||
        (b.height || 0) - (a.height || 0),
    );
    const about = s =>
      [s.live ? "Live" : s.duration ? clock(s.duration) : "", s.height ? s.height + "p" : ""]
        .filter(Boolean)
        .join(" · ");
    const play = (s, main) => async () =>
      api("/api/stream", {
        words: await words(),
        url: s.url,
        headers: s.headers,
        title: tab.title,
        page: tab.url,
        at: s.live ? 0 : video?.at,
      }).catch(e => {
        if (!main || !video?.length || !REFUSED.includes(e.code)) throw e;
        return byPage();
      });
    if (!good.length && video) {
      say("");
      playPage();
    } else if (!good.length)
      say([looked[0].error, looked[0].hint].filter(Boolean).join(". "), true);
    else {
      say("");
      $("about").textContent = [host, about(good[0])].filter(Boolean).join(" · ");
      main("Play on TV", play(good[0], true));
      later({ do: "page", url: tab.url, title: tab.title });
      if (good.length > 1) {
        const p = document.createElement("p");
        p.className = "small";
        p.textContent = "Not the right one? Other videos on this page";
        $("more").append(p);
        $("more").hidden = false;
      }
      good.slice(1, 4).forEach(s => {
        const b = document.createElement("button"),
          t = document.createElement("span");
        b.className = "also";
        b.innerHTML = `<svg class="f" viewBox="0 0 24 24"><path d="${PLAY}"/></svg>`;
        t.textContent = about(s) || new URL(s.url).hostname;
        b.append(t);
        b.onclick = () => put(b, play(s));
        $("more").append(b);
      });
    }
  } catch (e) {
    say(e.message, true);
  }
