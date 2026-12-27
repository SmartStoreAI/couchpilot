// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- what stands under each mission's cover: one function for each, which gives the elements ----
const intro = t => el("p", "t2", t);
const big = (t, go, ink = true) => {
  const b = el("button", "pill big" + (ink ? " ink" : ""), t);
  b.onclick = () => {
    tick();
    go(b);
  };
  return b;
};
const lined = (...x) => {
  const l = el("div", "line");
  l.append(...x);
  return l;
};

// Movie Night
const deal = async () => {
  await api("/api/party", { deal: true });
  panel(true);
};
const guests = people => {
  if (!people.length) return el("p", "t2", "No guests yet. Join from this phone to vote too.");
  const one = x => {
    const b = el("button", "pill", x.name + (x.done ? " \u2713" : "") + "  \u00d7");
    b.setAttribute("aria-label", `Remove ${x.name}`);
    b.onclick = async () => {
      await api("/api/party", { away: x.name });
      panel(true);
    };
    return b;
  };
  return lined(...people.map(one));
};
function partyPanel() {
  if (!party.on)
    return [
      intro(
        "Share the QR code, no app needed. Everyone swipes on Spudnik's picks, and the first match plays automatically.",
      ),
      big("Start Movie Night", async () => {
        party = await api("/api/party", { begin: true });
        panel(true);
      }),
    ];
  const end = async () => {
    await api("/api/party", { end: true });
    panel(true);
  };
  if (party.winner !== null) {
    const title = el("h2", "", party.picks[party.winner].title);
    title.style = "font-size:24px;margin-bottom:14px";
    const play = async () => {
      await api("/api/party", { play: true });
      closeMissions();
      tab("ask");
    };
    return [
      intro("It's a match!"),
      title,
      lined(big("Play Now", play), big("New Picks", deal, false), big("End", end, false)),
    ];
  }
  const code = el("img", "code");
  code.src = "/party.svg";
  code.alt = "Movie Night QR code";
  const join = async () => {
    const code = (await api("/api/party/code")).code;
    open("/party?c=" + code, "_blank");
  };
  const tryDeal = async () => {
    try {
      await deal();
    } catch (e) {
      say(e.message);
      panel(true);
    }
  };
  const choices = lined(
    big(party.picks.length ? "New Picks" : "Deal Picks", tryDeal),
    big("Join on This Phone", join, false),
    big("End", end, false),
  );
  choices.classList.add("deal");
  return [
    code,
    guests(party.people),
    party.waiting ? el("p", "doing", "Spudnik is picking…") : choices,
    party.picks.length
      ? intro(`${party.picks.length} picks sent. Waiting for everyone to swipe…`)
      : "",
  ];
}

// Babel Captions
function captionsPanel(on) {
  const choice = el("select", "field");
  choice.style.cssText = "width:auto;text-align-last:center;margin-bottom:12px";
  choice.setAttribute("aria-label", "Caption Language");
  for (const language of new Set([tongue, ...LANGUAGES])) {
    const o = el("option", "", language);
    o.value = language;
    choice.append(o);
  }
  choice.value = tongue;
  choice.onchange = () => {
    tongue = localStorage.tongue = choice.value;
    if (on) command("captions", { on: true, language: tongue });
  };
  const start = async () => {
    if (!on) await command("captions", { on: true, language: tongue });
    captionsOn();
  };
  const buttons = [big(on ? "Show Captions" : "Start Live Captions", start)];
  if (on) buttons.push(big("Stop", () => command("captions", { on: false }), false));
  return [
    intro(
      "Live translated captions on your phone for any video cast from CouchPilot, even without subtitles.",
    ),
    choice,
    el("br"),
    lined(...buttons),
  ];
}

// Autopilot
function lineupPanel(on) {
  if (on) {
    const { name, items, at } = news.lineup,
      list = el("ul", "list card");
    items.forEach((x, n) => {
      const press = () =>
        n > at ? command("lineup", { drop: n }) : command("lineup", { go: n < at ? n : n + 1 });
      const about = [n === at ? "Playing now" : "", x.trouble || x.about];
      const word = n === at ? "Skip" : n < at ? "Replay" : "Remove";
      const li = row(x.title, word, press, about.filter(Boolean).join(". "));
      if (n === at) li.className = "on";
      list.append(li);
    });
    const stop = big("Stop Autopilot", () => command("lineup", { stop: true }), false);
    return [el("h2", "", name), list, lined(stop)];
  }
  const form = el("form"),
    wish = el("input", "field"),
    gap = el("div");
  wish.placeholder = "e.g., Two cozy holiday hours";
  wish.setAttribute("aria-label", "Lineup prompt");
  gap.style = "height:12px";
  form.append(
    wish,
    gap,
    big("Start Autopilot", () => form.requestSubmit()),
  );
  form.onsubmit = e => {
    e.preventDefault();
    const t = wish.value.trim() || wish.placeholder;
    closeMissions();
    ask(`Make me a channel with a lineup: ${t}. Pick well, keep it going, and start it.`);
  };
  return [
    intro("Enter a mood or duration. Spudnik builds a custom lineup and plays it back-to-back."),
    form,
  ];
}

// Peanut Gallery
function galleryPanel(on) {
  const { quips, left } = news.gallery,
    list = el("ul", "list card");
  for (const q of quips.slice().reverse()) {
    const li = el("li", "item");
    li.append(el("span", "", q.text));
    list.append(li);
  }
  const switch_ = () => command("gallery", { on: !on });
  return [
    intro(
      on
        ? `Spudnik is watching along. ${left} quips left tonight.`
        : "Spudnik chimes in with spoiler-free commentary every few minutes while you watch (up to 15 times).",
    ),
    lined(big(on ? "Quiet Spudnik" : "Start Commentary", switch_, !on)),
    quips.length ? list : "",
  ];
}

// Neighbor Mode
const dial = (label, value, less, more) => {
  const d = el("div", "dial"),
    s = el("div", "step"),
    a = el("button", "", "\u2212"),
    b = el("button", "", "+");
  a.setAttribute("aria-label", label + ", less");
  b.setAttribute("aria-label", label + ", more");
  a.onclick = less;
  b.onclick = more;
  s.append(a, el("b", "", value), b);
  d.append(el("span", "", label), s);
  return d;
};
function nightPanel() {
  const { on, ceiling, from, to } = news.night,
    set = x => command("night", { on, ...x }),
    dials = el("div", "list card");
  const hour = (label, name, now) =>
    dial(
      label,
      HOUR(now),
      () => set({ [name]: (now + 23) % 24 }),
      () => set({ [name]: (now + 1) % 24 }),
    );
  dials.append(
    dial(
      "Max Volume",
      String(ceiling),
      () => set({ ceiling: ceiling - 1 }),
      () => set({ ceiling: ceiling + 1 }),
    ),
    hour("Start Time", "from", from),
    hour("End Time", "to", to),
  );
  return [
    intro("Caps your TV volume overnight, even if someone uses the TV's own remote."),
    lined(big(on ? "Turn Off" : "Turn On", () => set({ on: !on }), !on)),
    dials,
  ];
}

const PANELS = {
  party: partyPanel,
  captions: captionsPanel,
  lineup: lineupPanel,
  gallery: galleryPanel,
  night: nightPanel,
};
