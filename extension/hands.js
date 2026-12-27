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
    '.vjs-big-play-button,.jw-icon-display,.jw-display-icon-container,.plyr__control--overlaid,.art-control-playAndPause,.art-state,.dplayer-play-icon,.mejs__overlay-button,.fp-play,.ytp-large-play-button,media-play-button,[class*="play-button" i],[class*="playbutton" i],[class*="btn-play" i],[class*="big-play" i],[id*="play-button" i],button[aria-label*="play" i],button[title*="play" i],button[aria-label*="phát" i],[role=button][aria-label*="play" i]';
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
  const buttons = () =>
    [
      ...document.querySelectorAll(
        'button,[role=button],[role=tab],[role=option],[onclick],li[class*="server" i],[class*="server" i] a,[class*="episode" i] a',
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
  return {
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
