// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- the conversation ----
const DOING = {
  picture: "Checking the picture settings…",
  checkup: "Checking the issue…",
  repair: "Fixing it…",
  report: "Preparing a bug report…",
  look: "Checking the TV screen…",
  listen: "Listening to audio…",
  control: "Controlling the TV…",
  library: "Searching your libraries…",
  browse: "Browsing the site…",
  human: "Waiting for you. Tick the box in the window on your Mac…",
  site_note: "Saving a note…",
  mirror: "Showing your Mac's screen…",
  play: "Starting on TV…",
  open_app: "Opening on TV…",
  press: "Navigating the TV…",
  suggest: "Finding recommendations…",
  propose_site: "Asking about a site…",
  history: "Checking watch history…",
  remember: "Saving preference…",
  sleep_timer: "Setting sleep timer…",
  lineup: "Working on your playlist…",
  WebSearch: "Searching the web…",
};
function inline(to, text) {
  // bold and links to https only; everything else stays plain text
  for (const part of text.split(
    /(\*\*[^*]+\*\*|\[[^\]]+\]\(https:\/\/[^\s)]+\)|Settings (?:→|>) [A-Z][\w ]+)/,
  )) {
    const link = part.match(/^\[([^\]]+)\]\((https:.+)\)$/);
    if (/^\*\*.+\*\*$/.test(part)) to.append(el("b", "", part.slice(2, -2)));
    else if (link) {
      const a = el("a", "", link[1]);
      a.href = link[2];
      a.target = "_blank";
      a.rel = "noreferrer";
      to.append(a);
    } else if (settingsNamed(part)) {
      const [, name] = settingsNamed(part),
        b = el("button", "to", "Settings → " + name);
      b.onclick = () => openSettings(name);
      to.append(b, part.slice(part.indexOf(name) + name.length));
    } else to.append(part.replace(/\*([^*\n]+)\*/g, "$1"));
  }
}
function words(to, text) {
  let list;
  for (const line of text.split("\n")) {
    const item = line.match(/^\s*(?:[-*•]|\d+\.)\s+(.*)/);
    if (item) {
      list ||= to.appendChild(el("ul"));
      inline(list.appendChild(el("li")), item[1]);
    } else {
      list = null;
      if (line.trim()) inline(to.appendChild(el("p")), line.replace(/^#+\s*/, ""));
    }
  }
}
const APPS = {
  netflix: "Netflix",
  youtube: "YouTube",
  disney: "Disney+",
  prime: "Prime Video",
  hulu: "Hulu",
  max: "Max",
  tubi: "Tubi",
};
const suggested = c => ({
  name: c.title,
  about: [[c.where, c.about].filter(Boolean).join(", "), c.why].filter(Boolean).join(". "),
  add: () =>
    c.ready
      ? addThis({
          title: c.title,
          about: c.about,
          url: c.url,
          file: c.file,
          video: c.video,
          art: c.poster,
        })
      : askToAdd(c.title, [APPS[c.app], c.url].filter(Boolean).join(", "))(),
  art: c.poster && (c.poster.includes(".") ? "/shot/" + c.poster : `/art/${c.poster}.jpg`),
  go: () =>
    c.ready
      ? act(
          "/api/open",
          { title: c.title, url: c.url, file: c.file, app: c.app, video: c.video },
          `Starting ${c.title}…`,
        )
      : ask(
          c.url
            ? `Put on ${plain(c.title)}. If it is a series, start where I left off, or at the first episode. Its page: ${c.url}`
            : APPS[c.app]
              ? `Play ${plain(c.title)} on ${APPS[c.app]}`
              : `Find ${plain(c.title)} and play it on the TV`,
        ),
});
function draft(m, last) {
  if (m.role === "you") {
    const box = el("div", "you");
    if (m.shot) {
      const i = el("img");
      i.src = "/shot/" + m.shot;
      i.alt = "TV screenshot";
      box.append(i);
    }
    box.append(m.text);
    return box;
  }
  const box = el("div", "agent");
  if (m.text) words(box.appendChild(el("div", "say")), m.text);
  if (m.cards) {
    const g = el("div", "reel");
    box.style.maxWidth = "none";
    g.append(
      ...m.cards.map(suggested).map(c => {
        const b = el("button"),
          a = el("div", "art");
        a.append(picture(c.art, c.name));
        b.append(a, el("b", "", c.name), el("p", "", c.about));
        b.onclick = () => {
          tick();
          c.go();
        };
        return addable(b, c.name, c.add);
      }),
    );
    box.append(g);
  }
  if (m.confirm) {
    const d = el("div", "line"),
      yes = el("button", "pill ink", m.confirm.label.startsWith("Press OK") ? "Press OK" : "Yes"),
      no = el("button", "pill", "No");
    yes.onclick = () => api("/api/confirm", { id: m.confirm.id, yes: true });
    no.onclick = () => api("/api/confirm", { id: m.confirm.id });
    d.style.marginTop = "8px";
    box.append(el("p", "asked", m.confirm.label), d);
    d.append(yes, no);
  }
  if (m.problem) box.append(el("p", "problem", m.problem));
  if (last && talk.busy && !m.confirm && (m.doing || !m.text))
    box.append(
      el(
        "p",
        "doing",
        m.doing.startsWith("listen ")
          ? `Listening to audio (part ${m.doing.slice(7)})…`
          : DOING[m.doing] || "Thinking…",
      ),
    );
  return box;
}
let drawn = [],
  mindless = false; // no AI is connected
function show() {
  const log = $("log"),
    pane = $("ask"),
    low = pane.scrollHeight - pane.scrollTop - pane.clientHeight < 140,
    keys = talk.messages.map(
      (m, i) => JSON.stringify(m) + (i === talk.messages.length - 1 && talk.busy),
    );
  if (!keys.length || !drawn.length || (keys[0] !== drawn[0] && keys.length > 1)) {
    log.replaceChildren();
    drawn = [];
  }
  if (!keys.length) {
    const h = el("div");
    h.id = "hello";
    const face = el("img");
    face.src = "/cover/spudnik.webp";
    face.alt = "";
    h.append(
      face,
      el("h2", "", "What are we watching?"),
      el(
        "p",
        "t2",
        mindless
          ? "Connect Claude, Codex or Antigravity to talk to Spudnik."
          : "Ask about what's playing, or tell me what you're in the mood for.",
      ),
    );
    if (mindless) {
      const b = el("button", "pill ink", "Connect an AI");
      b.style.marginTop = "16px";
      b.onclick = () => {
        tab("setup");
        page("brain");
      };
      h.append(b);
    }
    log.append(h);
  }
  keys.forEach((k, i) => {
    if (k === drawn[i]) return;
    const d = draft(talk.messages[i], i === keys.length - 1);
    log.children[i] ? log.children[i].replaceWith(d) : log.append(d);
  });
  while (log.children.length > Math.max(keys.length, 1)) log.lastChild.remove();
  drawn = keys;
  $("arrow").setAttribute("d", talk.busy ? STOP : SEND);
  $("send").setAttribute("aria-label", talk.busy ? "Stop" : "Send");
  if (low) requestAnimationFrame(() => (pane.scrollTop = pane.scrollHeight));
}
async function ask(text, look) {
  if (talk.busy) return say("Still working on your last request");
  tab("ask");
  say("");
  // Shown at once: a look can take the TV a few seconds.
  talk = {
    ...talk,
    busy: true,
    messages: [
      ...talk.messages,
      { role: "you", text },
      { role: "agent", text: "", doing: look ? "look" : "" },
    ],
  };
  show();
  try {
    await api("/api/ask", { text, look });
    $("ask").scrollTop = 1e9;
    return true;
  } catch (e) {
    say(e.message);
    follow();
  }
}
const LOOK = ["What's happening here, and who is on screen?", "What's on the TV screen now?"];
function explains() {
  $("explain").hidden = !active() || mindless;
  $("chips").hidden = mindless;
  const at = `${clock(now.position)} · ${now.state === "playing" ? "Pauses the video" : "Paused"}`;
  if ($("explainat").textContent !== at) $("explainat").textContent = at;
}
$("explain").onclick = () => {
  tick();
  ask(LOOK[0], true);
};
function chips() {
  const watching = [
    [
      "What did they say?",
      "What did they just say, and what does it mean? Give it in the language I write in.",
    ],
    [
      "Catch me up",
      "Catch me up on this episode so far, up to where we are now: listen to it rather than guess. No spoilers past here.",
    ],
    ["Find a scene", "", "compose"],
    ["Cast & crew", "Who made this, who's in it, and anything interesting about it? No spoilers."],
    ["What's this song?", "What music is playing right now?"],
    ["More like this", "Find me something similar I can watch next."],
  ];
  const idle = [
    ["What should I watch?", "What should I watch tonight, going by what I've watched?"],
    ["Continue watching", "Put on the next bit of what I was last watching."],
    ["Surprise me", "Surprise me: pick one thing I'd love and haven't seen."],
    ["What's on screen?", LOOK[1], true],
  ];
  $("chips").replaceChildren(
    ...(active() ? watching : idle).map(([name, text, look]) => {
      const b = el("button", "pill", name);
      b.type = "button";
      b.onclick = () =>
        look === "compose"
          ? (($("text").value = "Take me to the scene where "), grow(), $("text").focus())
          : ask(text, look);
      return b;
    }),
  );
}
$("form").onsubmit = async e => {
  e.preventDefault();
  if (talk.busy) return api("/api/chat/stop", {});
  const t = $("text").value.trim();
  if (!t) return;
  $("text").value = "";
  grow();
  if (!(await ask(t))) {
    $("text").value = t;
    grow();
  }
};
const grow = () => {
  const t = $("text");
  t.style.height = "42px";
  t.style.height = Math.min(t.scrollHeight, 120) + "px";
};
$("text").oninput = grow;
$("text").onkeydown = e => {
  if (e.key === "Enter" && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    if (!talk.busy) $("form").requestSubmit();
  }
};
// With the phone's keyboard up, the dock makes room for the words.
visualViewport?.addEventListener("resize", () => {
  $("app").classList.toggle(
    "typing",
    innerHeight - visualViewport.height > 120 ||
      (document.documentElement.clientHeight < 480 &&
        document.activeElement?.tagName === "TEXTAREA"),
  );
  $("app").style.height = visualViewport.height + "px";
  scrollTo(0, 0);
});
let line;
function follow() {
  line?.close();
  line = new EventSource("/api/chat");
  line.onmessage = e => {
    const d = JSON.parse(e.data);
    if (!d.last) talk = d;
    else if (talk.messages.length === d.n)
      talk = { ...talk, busy: d.busy, messages: [...talk.messages.slice(0, -1), d.last] };
    else return follow();
    show();
  };
}
