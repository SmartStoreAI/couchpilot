// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// Two jobs. It notes each tab's video streams, with the request headers its site expects, for the
// CouchPilot TV button. And it is the couch agent's hands: it opens pages of the sites saved in
// CouchPilot, in a quiet tab, and hands back their text or their stream. It talks only to this Mac.
import { PORT, KEY } from "./config.local.js";
const pending = new Map(),
  ALL = { urls: ["<all_urls>"] };
let turn = Promise.resolve();
const inOrder = job => (turn = turn.then(job, job));
const KEEP = ["user-agent", "referer", "origin", "cookie", "authorization"];
const path = url => {
  try {
    return new URL(url).pathname.toLowerCase();
  } catch {
    return "";
  }
};

chrome.webRequest.onBeforeSendHeaders.addListener(
  d => {
    if (d.tabId < 0) return;
    if (d.type === "main_frame") {
      inOrder(async () => {
        await chrome.storage.session.remove("t" + d.tabId);
        chrome.action.setBadgeText({ tabId: d.tabId, text: "" }).catch(() => {});
      });
      return;
    }
    if (!["media", "xmlhttprequest", "other"].includes(d.type)) return;
    pending.set(
      d.requestId,
      Object.fromEntries(
        d.requestHeaders
          .filter(h => KEEP.includes(h.name.toLowerCase()))
          .map(h => [h.name, h.value]),
      ),
    );
    if (pending.size > 500) pending.delete(pending.keys().next().value);
  },
  ALL,
  ["requestHeaders", "extraHeaders"],
);

chrome.webRequest.onHeadersReceived.addListener(
  d => {
    const headers = pending.get(d.requestId);
    pending.delete(d.requestId);
    if (!headers || d.statusCode >= 300) return;
    const type = (
        d.responseHeaders.find(h => h.name.toLowerCase() === "content-type")?.value || ""
      ).toLowerCase(),
      p = path(d.url);
    const hls = type.includes("mpegurl") || p.endsWith(".m3u8");
    // Script-driven players fetch pieces as video/mp4 too; only a whole file is asked for by the page's own player.
    const file =
      d.type === "media" &&
      !type.includes("mp2t") &&
      !/\.(ts|m4s)$/.test(p) &&
      (type.startsWith("video/") || /\.(mp4|m4v|webm|mov)$/.test(p));
    if (!hls && !file) return;
    inOrder(async () => {
      const id = "t" + d.tabId,
        seen = (await chrome.storage.session.get(id))[id] || [];
      if (seen.some(s => s.url === d.url)) return;
      seen.push({ url: d.url, headers, hls });
      await chrome.storage.session.set({ [id]: seen.slice(-12) });
      chrome.action.setBadgeBackgroundColor({ color: "#b3401c" });
      chrome.action.setBadgeText({ tabId: d.tabId, text: "TV" }).catch(() => {});
    });
  },
  ALL,
  ["responseHeaders"],
);

chrome.tabs.onRemoved.addListener(id => inOrder(() => chrome.storage.session.remove("t" + id)));

// ---------- the couch agent's hands ----------
// Only simple moves live here; what to do with them is decided on the Mac (couchpilot/browser/hands.py), and what runs
// inside a page is hands.js, read from this folder each time. So neither needs this extension reloaded.
// The one rule that does live here: a tab of the agent's is only ever read or touched on a saved site.
const sleep = ms => new Promise(r => setTimeout(r, ms));
const call = (method, body) =>
  fetch(`http://127.0.0.1:${PORT}/api/bridge`, {
    method,
    headers: { "X-Key": KEY, "X-TV": "1", ...(body && { "Content-Type": "application/json" }) },
    body: body && JSON.stringify(body),
  }).then(r => {
    if (!r.ok) throw new Error(r.status);
    return r.json();
  });
const saved = (url, hosts) => {
  try {
    const u = new URL(url);
    return (
      /^https?:$/.test(u.protocol) &&
      hosts.some(h => u.hostname === h || u.hostname.endsWith("." + h))
    );
  } catch {
    return false;
  }
};
const mine = async () => (await chrome.storage.session.get("mine")).mine || {};
const keep = change =>
  inOrder(async () => {
    const m = await mine();
    change(m);
    await chrome.storage.session.set({ mine: m });
  });
let clicked = 0,
  clickedIn = 0;
// Pop-up adverts: opened by the agent's tab, or in the moment after its click.
chrome.tabs.onCreated.addListener(async t => {
  const m = await mine(),
    ad =
      Date.now() - clicked < 1500 &&
      !t.openerTabId &&
      t.windowId === clickedIn &&
      !/^chrome:/.test(t.pendingUrl || t.url || "");
  if (!m[t.id] && (ad || (t.openerTabId && m[t.openerTabId])))
    chrome.tabs.remove(t.id).catch(() => {});
});
chrome.tabs.onRemoved.addListener(id =>
  keep(m => {
    delete m[id];
  }),
);

async function ours(job) {
  const tab = (await mine())[job.tab] && (await chrome.tabs.get(job.tab).catch(() => null));
  if (!tab) throw new Error("That tab is gone");
  if (!saved(tab.url, job.hosts)) throw new Error("The page led to a site that is not saved");
  return tab;
}
const moves = {
  async open(job) {
    if (!saved(job.url, job.hosts)) throw new Error("That site is not saved");
    clicked = 0; // this one is ours, not an advert
    // On a Mac, Chrome can be running with no window at all.
    const tab = await chrome.tabs
      .create({ url: job.url, active: false })
      .catch(async () => (await chrome.windows.create({ url: job.url, focused: false })).tabs[0]);
    await keep(m => {
      m[tab.id] = Date.now();
    });
    await chrome.tabs.update(tab.id, { muted: true });
    for (let i = 0; i < 80 && (await chrome.tabs.get(tab.id)).status !== "complete"; i++)
      await sleep(200);
    try {
      const t = await ours({ ...job, tab: tab.id });
      return { tab: tab.id, url: t.url, title: t.title };
    } catch (e) {
      chrome.tabs.remove(tab.id).catch(() => {});
      throw e;
    }
  },
  async run(job) {
    await ours(job);
    // Still in use, so not one that a restart left behind.
    if (Date.now() - (await mine())[job.tab] > 60000)
      await keep(m => {
        m[job.tab] = Date.now();
      });
    const target = { tabId: job.tab, allFrames: !!job.all };
    await chrome.scripting.executeScript({ target, files: ["hands.js"] });
    const r = await chrome.scripting.executeScript({
      target,
      args: [job.name, job.args || []],
      func: (name, args) => globalThis.couchHands[name](...args),
    });
    return { results: r.map(x => x.result).filter(x => x != null) };
  },
  async streams(job) {
    const t = await ours(job);
    await turn;
    const id = "t" + job.tab;
    return {
      url: t.url,
      title: t.title,
      streams: (await chrome.storage.session.get(id))[id] || [],
    };
  },
  // Chrome holds back players in tabs that are not showing. This shows ours, and puts the other back.
  async show(job) {
    const tab = await ours(job),
      [front] = await chrome.tabs.query({ active: true, windowId: tab.windowId });
    if (front.id !== tab.id)
      await keep(m => {
        m.front = front.id;
      });
    await chrome.tabs.update(tab.id, { active: true });
    return {};
  },
  // Behind a locked screen or another window, Chrome calls a page hidden and stops drawing it. For ours, until it is
  // closed, it goes on as if it were showing: seen, in front, and drawn (which is what the tiny pictures are for).
  async awake(job) {
    await ours(job);
    const target = { tabId: job.tab };
    await chrome.debugger.attach(target, "1.3").catch(() => {});
    for (const [method, params] of [
      ["Emulation.setFocusEmulationEnabled", { enabled: true }],
      ["Page.setWebLifecycleState", { state: "active" }],
      ["Page.startScreencast", { format: "jpeg", quality: 1, maxWidth: 64, maxHeight: 64 }],
    ])
      await chrome.debugger.sendCommand(target, method, params);
    return {};
  },
  // A press the page cannot tell from a person's, for players that insist on one.
  async click(job) {
    await ours(job);
    const target = { tabId: job.tab },
      at = { x: job.x, y: job.y, button: "left", clickCount: 1 };
    const mine = await chrome.debugger.attach(target, "1.3").then(
      () => true,
      () => false,
    ); // `awake` may be holding it
    clicked = Date.now();
    clickedIn = (await chrome.tabs.get(job.tab)).windowId;
    try {
      for (const type of ["mousePressed", "mouseReleased"])
        await chrome.debugger.sendCommand(target, "Input.dispatchMouseEvent", { type, ...at });
    } finally {
      if (mine) await chrome.debugger.detach(target).catch(() => {});
    }
    return {};
  },
  // What the person has in front of them, when they press "send it to the TV". Reads what the button in the toolbar reads.
  async front() {
    const w = await chrome.windows.getLastFocused().catch(() => null),
      [tab] = w ? await chrome.tabs.query({ active: true, windowId: w.id }) : [];
    // Not ours to see: another profile's window is in front, or a page of Chrome's own. Saying so is the answer; the Mac then shows it another way.
    if (!w?.focused || !tab?.url) return { elsewhere: !w?.focused };
    await turn;
    const id = "t" + tab.id;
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
    const seen = await chrome.scripting
      .executeScript({ target: { tabId: tab.id, allFrames: true }, func: biggest })
      .then(
        r => r.map(x => x.result).filter(Boolean),
        () => [],
      );
    return {
      tab: tab.id,
      url: tab.url,
      title: tab.title,
      streams: (await chrome.storage.session.get(id))[id] || [],
      video: seen.sort((a, b) => b.area - a.area)[0] || null,
    };
  },
  // The person asked for their sign-in on one saved site to be brought to CouchPilot's own browser: that site's cookies,
  // and no others. Google and the like do not allow signing in inside an app, but here they are signed in already.
  async cookies(job) {
    if (!saved(job.url, job.hosts)) throw new Error("That site is not saved");
    const found = [
      ...(await chrome.cookies.getAll({ url: job.url })),
      ...(await chrome.cookies.getAll({ domain: new URL(job.url).hostname.replace(/^www\./, "") })),
    ];
    const once = new Map(found.map(c => [[c.domain, c.path, c.name].join(), c]));
    return { cookies: [...once.values()] };
  },
  async pause(job) {
    await chrome.scripting
      .executeScript({
        target: { tabId: job.tab, allFrames: true },
        func: () => document.querySelectorAll("video").forEach(v => v.pause()),
      })
      .catch(() => {});
    return {};
  },
  async close(job) {
    const m = await mine();
    // Back to what was showing, unless the person has moved on by themselves.
    if (m.front && (await chrome.tabs.get(job.tab).catch(() => null))?.active)
      await chrome.tabs.update(m.front, { active: true }).catch(() => {});
    if (m[job.tab]) await chrome.tabs.remove(job.tab).catch(() => {});
    await keep(x => {
      delete x[job.tab];
      delete x.front;
    });
    return {};
  },
};

// CouchPilot was updated: its new extension is in the folder already, and Chrome only has to read it.
async function renew() {
  const there = await fetch(chrome.runtime.getURL("manifest.json"))
    .then(r => r.json())
    .catch(() => null);
  const newer = there && there.version !== chrome.runtime.getManifest().version;
  if (newer && !Object.keys(await mine()).length) chrome.runtime.reload();
}
let listening = false;
async function listen() {
  for (const [id, since] of Object.entries(await mine()))
    if (id !== "front" && Date.now() - since > 180000) chrome.tabs.remove(+id).catch(() => {}); // left behind by a restart
  await renew();
  if (listening) return;
  listening = true;
  for (;;) {
    try {
      const job = await call("GET");
      if (job.id) {
        await call("POST", { got: job.id });
        const move = Object.hasOwn(moves, job.op)
          ? moves[job.op]
          : async () => {
              throw new Error(
                "This extension is older than the app. Press its reload arrow at chrome://extensions.",
              );
            };
        await call(
          "POST",
          await move(job).then(
            result => ({ id: job.id, result }),
            e => ({ id: job.id, error: String(e.message || e) }),
          ),
        );
      }
    } catch {
      await sleep(3000);
    }
    await chrome.storage.session.get("awake"); // using the API is what keeps this worker alive
  }
}
chrome.alarms.create("listen", { periodInMinutes: 0.5 });
chrome.alarms.onAlarm.addListener(listen);
chrome.runtime.onStartup.addListener(listen);
chrome.runtime.onInstalled.addListener(listen);
listen();
