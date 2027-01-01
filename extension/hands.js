// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// What the couch agent can do inside a page. Read from this folder at every use, so a change here works at once.
globalThis.couchHands = (() => {
  const tidy = s => (s || "").replace(/\s+/g, " ").trim();
  const seen = e => {
    const r = e.getBoundingClientRect(),
      s = getComputedStyle(e);
    return (
      r.width > 8 &&
      r.height > 8 &&
      s.visibility !== "hidden" &&
      s.display !== "none" &&
      s.opacity !== "0"
    );
  };
  const size = e => {
    const r = e.getBoundingClientRect();
    return r.width * r.height;
  };
  const biggest = q =>
    [...document.querySelectorAll(q)].filter(seen).sort((a, b) => size(b) - size(a))[0];
  const PLAY =
    '[class*="click-to-load" i],[class*="click-to-play" i],.vjs-big-play-button,.jw-icon-display,.jw-display-icon-container,.plyr__control--overlaid,.art-control-playAndPause,.art-state,.dplayer-play-icon,.mejs__overlay-button,.fp-play,.ytp-large-play-button,media-play-button,[class*="play-button" i],[class*="playbutton" i],[class*="btn-play" i],[class*="big-play" i],[id*="play-button" i],button[aria-label*="play" i],button[title*="play" i],button[aria-label*="phát" i],[role=button][aria-label*="play" i]';
  // Never pressed for the agent, whatever a page or a chat says.
  const NEVER =
    /delete|remove|\bbuy|\bpay|purchase|premium|subscri|upgrade|donat|\bsend|\bpost\b|submit|comment|confirm|sign ?(out|up|in)|log ?(out|in)|install|download|allow|xóa|xoá|mua|thanh toán|nạp|đăng (xuất|ký|nhập)|gửi|bình luận|xác nhận|tải/i;
  const says = e =>
    [
      e.innerText,
      e.value,
      ...["aria-label", "title", "alt", "class", "id", "formaction"].map(a => e.getAttribute?.(a)),
    ]
      .filter(x => typeof x === "string" && x.length < 200)
      .join(" ")
      .replace(/[-_]/g, " ");
  // The thing itself, and any button or link it sits in: a harmless label can be the front of a harmful button.
  const safe = e => {
    for (let n = e; n && n !== document.body; n = n.parentElement) {
      if (n !== e && !n.matches("button,a,[role=button],label")) continue;
      if (NEVER.test(says(n)) || (n.type === "submit" && n.form)) return false;
      if (n.matches?.("a[href]") && !/^javascript:/i.test(n.href)) {
        try {
          if (new URL(n.href).origin !== location.origin) return false;
        } catch {
          return false;
        }
      }
    }
    return true;
  };
  // What the page only marks as something to press by the hand the mouse turns into, the biggest first: often a
  // cover over the player.
  const pointed = e => getComputedStyle(e).cursor === "pointer";
  const covers = () =>
    [...document.querySelectorAll("div,span,img,p")]
      .filter(e => pointed(e) && !pointed(e.parentElement) && seen(e))
      .sort((a, b) => size(b) - size(a))
      .slice(0, 8);
  const buttons = () =>
    [
      ...covers(),
      ...document.querySelectorAll(
        'button,[role=button],[role=tab],[role=option],[onclick],li[class*="server" i],[class*="server" i] a,[class*="episode" i] a,a[href="#"],a[href^="javascript:" i]',
      ),
    ]
      .filter(seen)
      // A server is often a list item around the one link that does the work.
      .map(e => {
        const inner = e.querySelectorAll("a,button,[role=button]");
        return inner.length === 1 ? inner[0] : e;
      })
      .filter((e, i, all) => all.indexOf(e) === i)
      .map(e => [e, tidy(e.innerText || e.getAttribute("aria-label") || e.title)])
      .filter(([e, t]) => t && t.length <= 40 && safe(e));
  // The one that is being taken, for as long as it is there; else the longest.
  const film = () =>
    (globalThis.couchFilm?.isConnected &&
      globalThis.couchFilm.duration > 0 &&
      globalThis.couchFilm) ||
    [...document.querySelectorAll("video")]
      .filter(v => v.duration > 0 && isFinite(v.duration))
      .sort((a, b) => b.duration - a.duration || size(b) - size(a))[0];
  // How many pictures a second the film has, by the film's own clock. 0: it could not be told.
  const pace = v =>
    new Promise(ok => {
      const times = [];
      setTimeout(() => ok(0), 1500);
      const next = (_, { mediaTime }) => {
        times.push(mediaTime);
        if (times.length < 25) return v.requestVideoFrameCallback(next);
        const steps = times
            .slice(1)
            .map((t, i) => t - times[i])
            .filter(d => d > 0.005)
            .sort((a, b) => a - b),
          usual = steps[steps.length >> 1],
          even = steps.filter(d => Math.abs(d - usual) < usual / 4);
        ok(even.length > 12 ? even.length / even.reduce((n, d) => n + d, 0) : 0);
      };
      v.requestVideoFrameCallback(next);
    });
  const AT_ONCE = 600000; // bytes of a tape handed over in one go
  // The box one types a title into. It has to say so itself: any other field is left alone.
  const LOOKS =
    /(^| )(search|searchbox|keywords?|query|t[iì]m|t[iì]m ki[eế]m|timkiem|buscar|rechercher|suche|cerca|cari)( |$)|検索|搜索|검색/i;
  const spaced = t =>
    ` ${(t || "").replace(/([a-z])([A-Z])/g, "$1 $2").replace(/[^\p{L}\p{N}]+/gu, " ")} `;
  const forSearch = e =>
    e.type === "search" ||
    !!e.closest("[role=search]") ||
    /^(q|s|kw|keyword|search|query)$/i.test(e.name) ||
    LOOKS.test(spaced([e.name, e.id, e.placeholder, e.getAttribute("aria-label")].join(" ")));
  const box = () =>
    [...document.querySelectorAll("input")]
      .filter(e => /^(search|text|)$/i.test(e.getAttribute("type") || ""))
      .filter(e => forSearch(e) && !e.disabled && !e.readOnly)
      .filter(e => !e.form?.querySelector("input[type=password],input[type=email],textarea"))
      .sort((a, b) => seen(b) - seen(a))[0];
  return {
    // Where this page's search leads: addresses with {words} in them.
    searches() {
      const to = [];
      for (const s of document.querySelectorAll('script[type="application/ld+json"]'))
        for (const m of s.textContent.matchAll(
          /"(?:urlTemplate|target)"\s*:\s*"(https?:[^"]+\{[^"}]+\}[^"]*)"/g,
        ))
          to.push(m[1].replace(/\\\//g, "/").replace(/\{[^}]+\}/, "{words}"));
      const e = box(),
        f = e?.form;
      if (f && e.name && f.method === "get" && /^https?:/.test(f.action)) {
        const more = [...f.querySelectorAll("input[type=hidden][name]")].map(
          h => "&" + encodeURIComponent(h.name) + "=" + encodeURIComponent(h.value),
        );
        to.push(
          f.action.split(/[?#]/)[0] + "?" + encodeURIComponent(e.name) + "={words}" + more.join(""),
        );
      }
      return [...new Set(to)];
    },
    // Every link with what it is about. Where the link itself says little, the card around it does.
    cards() {
      const names = new Map();
      for (const a of document.querySelectorAll("a[href]")) {
        const url = a.href.split("#")[0],
          img = a.querySelector("img");
        if (!/^https?:/.test(url)) continue;
        let said = [a.innerText, a.title, a.getAttribute("aria-label"), img?.alt].map(tidy);
        for (let up = a.parentElement, i = 0; up && i < 4; up = up.parentElement, i++) {
          if ([...up.querySelectorAll("a[href]")].some(x => x.href.split("#")[0] !== url)) break;
          if (up.querySelector("h1,input,select,form")) break; // a part of the page, which may repeat the question
          const all = tidy(up.innerText);
          if (all.length > 140) break; // no longer a card
          said.push(all);
        }
        said = [...new Set(said.filter(Boolean))];
        const name = said
          .filter((x, i) => !said.some((y, j) => j !== i && y.includes(x)))
          .join("\u2502");
        if (name.length > (names.get(url) || "").length) names.set(url, name.slice(0, 200));
      }
      return [...names].slice(0, 400).map(([url, name]) => [name, url]);
    },
    // Types a title into the page's own search box. False: there is none to be seen yet, and what may bring it out has
    // been pressed. `last`: then type into the one that cannot be seen.
    seek(words, last) {
      const e = box();
      if (!e || (!seen(e) && !last)) {
        [...document.querySelectorAll("button,a,[role=button],[onclick]")]
          .filter(x => seen(x) && LOOKS.test(spaced(says(x))) && safe(x))
          .find(x => !/^https?:/.test(x.getAttribute("href") || ""))
          ?.click();
        return false;
      }
      globalThis.couchBox = e;
      e.focus();
      // As the page's own script would see it typed.
      Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(e, words);
      e.dispatchEvent(
        new InputEvent("input", { bubbles: true, data: words, inputType: "insertText" }),
      );
      e.dispatchEvent(new Event("change", { bubbles: true }));
      return true;
    },
    // The subtitles this frame's player has, as files of their own: named in the page, or fetched by its script.
    words() {
      const FILE = /\.(vtt|srt|ass|ssa)$/i,
        found = new Map();
      for (const t of document.querySelectorAll("track[src]"))
        if (/^(subtitles|captions)?$/i.test(t.getAttribute("kind") || ""))
          found.set(t.src, {
            label: t.label,
            lang: t.srclang,
            shown: t.default || t.track?.mode === "showing",
          });
      for (const { name } of performance.getEntriesByType("resource"))
        if (/^https?:/.test(name) && FILE.test(new URL(name).pathname) && !found.has(name))
          found.set(name, {});
      const frame = location.href;
      return [...found].slice(0, 30).map(([url, about]) => ({ url, frame, ...about }));
    },
    // One of them: the page may read it where nobody else may. A very long one is too much for one message.
    text(frame, url) {
      if (frame !== location.href) return null;
      return fetch(url, { signal: AbortSignal.timeout(4000) })
        .then(r => (r.ok ? r.text() : null))
        .then(t => (t && t.length < 3e5 ? t : null))
        .catch(() => null);
    },
    // And presses Return there: in that very box, while it still holds the words. A form that sends something in is
    // submitted only when it says that it is for searching.
    enter(words) {
      const e = globalThis.couchBox,
        key = {
          key: "Enter",
          code: "Enter",
          keyCode: 13,
          which: 13,
          bubbles: true,
          cancelable: true,
        };
      if (!e?.isConnected || e.value !== words) return false;
      e.focus();
      const kept = e.dispatchEvent(new KeyboardEvent("keydown", key));
      e.dispatchEvent(new KeyboardEvent("keyup", key));
      const f = e.isConnected && e.form,
        asks =
          f &&
          (f.method === "get" || LOOKS.test(spaced([f.getAttribute("action"), f.id].join(" "))));
      if (kept && asks) f.requestSubmit();
      return true;
    },
    // This frame's film, once its player has it: how long it is, and how sharp.
    film() {
      const v = film(),
        extension = chrome.runtime.getManifest().version;
      globalThis.couchFrame ??= Math.random().toString(36).slice(2);
      const about = v && { d: v.duration, w: v.videoWidth, h: v.videoHeight, size: size(v) };
      return about ? { ...about, frame: globalThis.couchFrame, extension } : null;
    },
    // Plays the film from a moment on, silently and `rate` times as fast, and keeps what its player shows until it is taken. It stops `short` of
    // the end, since many pages go on to the next episode there.
    async record(frame, at, short, rate) {
      const v = film();
      if (!v || frame !== globalThis.couchFrame) return null;
      globalThis.couchTape?.stop();
      globalThis.couchFilm = v;
      v.muted = true;
      // Its pitch goes up with it, so that slowing it down again on the Mac gives back what was there.
      v.preservesPitch = false;
      v.playbackRate = rate;
      v.pause();
      if (Math.abs(v.currentTime - at) > 0.05) {
        const there = new Promise(ok => v.addEventListener("seeked", ok, { once: true }));
        v.currentTime = at;
        await Promise.race([there, new Promise(ok => setTimeout(ok, 10000))]);
      }
      // Taken from a film that stands still, Chrome gives no more pictures a second than the film has at its own speed.
      await v.play();
      const tape = { left: [], broken: false, ended: false, waits: false },
        rec = new MediaRecorder(v.captureStream(), {
          mimeType: 'video/mp4;codecs="avc1.640028,mp4a.40.2"',
          videoBitsPerSecond: 9e6,
          audioBitsPerSecond: 192000,
          videoKeyFrameIntervalDuration: 1000,
        });
      let inTurn = Promise.resolve();
      const listen = (what, then) => {
        v.addEventListener(what, then);
        return () => v.removeEventListener(what, then);
      };
      const enough = () => {
        if (v.currentTime < v.duration - short && !v.ended) return;
        deaf.forEach(f => f());
        v.pause();
        if (rec.state !== "inactive") rec.stop();
      };
      // While the player waits for its site nothing is taken, so that a moment keeps its place.
      const deaf = [
        listen("waiting", () => rec.state === "recording" && rec.pause()),
        listen("playing", () => rec.state === "paused" && rec.resume()),
        listen("ratechange", () => v.playbackRate !== rate && (v.playbackRate = rate)),
        listen("pause", () => !tape.waits && !v.ended && v.play().catch(() => {})),
        listen("timeupdate", enough),
        listen("ended", enough),
      ];
      rec.ondataavailable = e => {
        inTurn = inTurn.then(async () => {
          if (e.data.size) tape.left.push(new Uint8Array(await e.data.arrayBuffer()));
        });
      };
      rec.onerror = () => (tape.broken = true);
      rec.onstop = () => (inTurn = inTurn.then(() => (tape.ended = true)));
      tape.stop = () => {
        deaf.forEach(f => f());
        rec.onstop = rec.onerror = rec.ondataavailable = null;
        if (rec.state !== "inactive") rec.stop();
      };
      // Far enough ahead of the TV: the film stands still until the TV has caught up.
      tape.wait = on => {
        if (on === tape.waits || rec.state === "inactive") return;
        tape.waits = on;
        if (on) {
          rec.pause();
          v.pause();
        } else v.play().catch(() => {}); // and `playing` goes on taking
      };
      globalThis.couchTape = tape;
      const from = v.currentTime;
      rec.start(500);
      return { at: from, fps: await pace(v) };
    },
    take(frame, wait) {
      const tape = globalThis.couchTape;
      if (!tape || frame !== globalThis.couchFrame) return null;
      tape.wait(wait);
      const now = [];
      for (let room = AT_ONCE; room > 0 && tape.left.length; ) {
        const first = tape.left[0];
        now.push(first.subarray(0, room));
        if (first.length > room) tape.left[0] = first.subarray(room);
        else tape.left.shift();
        room -= first.length;
      }
      const all = new Uint8Array(now.reduce((n, p) => n + p.length, 0));
      now.reduce((n, p) => (all.set(p, n), n + p.length), 0);
      const { broken, ended } = tape;
      return { data: all.toBase64(), more: tape.left.length > 0, broken, ended };
    },
    read(find) {
      const links = [],
        had = new Set();
      for (const a of document.querySelectorAll("a[href]")) {
        const url = a.href.split("#")[0],
          img = a.querySelector("img"),
          name = tidy(a.innerText || a.getAttribute("aria-label") || a.title || img?.alt);
        if (!/^https?:/.test(url) || !name || had.has(url)) continue;
        had.add(url);
        links.push([name.slice(0, 90), url]);
      }
      const plain = h => {
        try {
          const u = new URL(h);
          return (u.origin + u.pathname).replace(/\/$/, "");
        } catch {
          return "";
        }
      };
      return {
        url: location.href,
        title: document.title,
        desc: (
          document.querySelector('meta[property="og:description"],meta[name="description"]')
            ?.content || ""
        ).slice(0, 600),
        text: (document.querySelector("main") || document.body).innerText
          .replace(/\n\s*\n+/g, "\n")
          .slice(0, 5000),
        links: links.slice(0, 160),
        linked:
          !!find && [...document.querySelectorAll("a[href]")].some(a => plain(a.href) === find),
      };
    },
    // Start whatever player this frame has. Says what it found, and where a real click would go.
    press() {
      const v = biggest("video") || document.querySelector("video"),
        b = [...document.querySelectorAll(PLAY)]
          .filter(e => seen(e) && safe(e))
          .sort((a, c) => size(c) - size(a))[0];
      if (v) {
        v.muted = true;
        v.play()?.catch(() => {});
      }
      if (b && (!v || v.paused || v.readyState < 2)) b.click();
      const aim = b || (v && seen(v) && v),
        r = aim && aim.getBoundingClientRect(),
        mid = r => ({ x: r.left + r.width / 2, y: r.top + r.height / 2 });
      return {
        top: window === top,
        player: !!(v || b),
        w: innerWidth,
        h: innerHeight,
        ...(r && mid(r)),
        frames:
          window === top
            ? [...document.querySelectorAll("iframe")]
                .filter(seen)
                .map(f => ({ w: f.clientWidth, h: f.clientHeight }))
            : [],
      };
    },
    // Where a real click would go: this page's own player, or the frame of the size that reported one. Checked again here, at the last moment.
    aim(w, h) {
      // The frame that has the player, or one just big enough to hold it: a player can sit a frame deeper.
      const f =
        w &&
        [...document.querySelectorAll("iframe")]
          .filter(f => seen(f) && f.clientWidth >= w - 5 && f.clientHeight >= h - 5)
          .sort((a, b) => size(a) - size(b))[0];
      const e =
        f ||
        [...document.querySelectorAll(PLAY)].filter(e => seen(e) && safe(e))[0] ||
        biggest("video");
      if (!e) return null;
      e.scrollIntoView({ block: "center", behavior: "instant" });
      const r = e.getBoundingClientRect(),
        x = r.left + r.width / 2,
        y = r.top + r.height / 2,
        hit = document.elementFromPoint(x, y);
      return hit && (hit === e || e.contains(hit) || safe(hit)) && safe(e) ? { x, y } : null;
    },
    // What the site itself has put away in this browser; some keep their sign-in here and not in a cookie.
    stored() {
      return Object.fromEntries(
        Object.entries(localStorage).filter(([k, v]) => k.length + v.length < 100000),
      );
    },
    store(all) {
      for (const [k, v] of Object.entries(all)) localStorage.setItem(k, v);
      return true;
    },
    // Is this a sign-in page, with nothing else on it?
    wall() {
      return (
        [...document.querySelectorAll('input[type="password"]')].some(seen) &&
        document.body.innerText.length < 2000
      );
    },
    // Does the site first want to see that a person is visiting? That is for the person: nothing here presses it.
    human() {
      return (
        document.title.startsWith("Just a moment") ||
        !!document.querySelector(
          '#challenge-form,#challenge-error-text,script[src*="/cdn-cgi/challenge-platform/"][src*="/orchestrate/"]',
        )
      );
    },
    buttons() {
      return [...new Set(buttons().map(([, t]) => t))].slice(0, 40);
    },
    choose(text) {
      const want = tidy(text).toLowerCase(),
        all = buttons(),
        hit =
          all.find(([, t]) => t.toLowerCase() === want) ||
          all.find(([, t]) => t.toLowerCase().includes(want));
      hit?.[0].click();
      return !!hit;
    },
  };
})();
