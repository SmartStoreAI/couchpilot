// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: the menu, and the one page of it that is open ----
const chromeButton = async () => {
  await api("/api/mac", { open: "chrome" });
  say(
    "Chrome and the extension folder are open on your Mac. Turn on Developer mode, click Load unpacked, and select that folder.",
  );
};
const MENU = [
  [
    "TV & Devices",
    [
      ["tv", "TV", "var(--soft)", "M3.500 5h17v11.500h-17zM8.500 20h7", () => chooseTV(true)],
      [
        "who",
        "Paired Devices",
        "var(--soft)",
        "M8 2.800h8a1.500 1.500 0 0 1 1.500 1.500v15.400a1.500 1.500 0 0 1-1.500 1.500H8a1.500 1.500 0 0 1-1.500-1.500V4.300A1.500 1.500 0 0 1 8 2.800zM10.800 18.200h2.400",
      ],
      [
        "screen",
        "Screen Access",
        "var(--soft)",
        "M3.500 12s3-6 8.500-6 8.500 6 8.500 6-3 6-8.500 6-8.500-6-8.500-6zM12 9.500a2.500 2.500 0 1 0 0 5 2.500 2.500 0 0 0 0-5z",
        () => screenAccess(),
      ],
      ...((IOS || DROID) && !onHome
        ? [
            [
              "install",
              "Add to Home Screen",
              "var(--soft)",
              "M8.500 4h7a4.500 4.500 0 0 1 4.500 4.500v7a4.500 4.500 0 0 1-4.500 4.500h-7A4.500 4.500 0 0 1 4 15.500v-7A4.500 4.500 0 0 1 8.500 4zM12 8.500v7M8.500 12h7",
              () => install(),
            ],
          ]
        : []),
      [
        "away",
        "Away From Home",
        "var(--soft)",
        "M12 3.500a8.500 8.500 0 1 0 0 17 8.500 8.500 0 0 0 0-17zM3.500 12h17M12 3.500c2.500 2.500 3.600 5.300 3.600 8.500s-1.100 6-3.600 8.500c-2.500-2.500-3.600-5.300-3.600-8.500S9.500 6 12 3.500",
      ],
    ],
  ],
  [
    "Sources",
    [
      [
        "services",
        "Streaming Services",
        "var(--soft)",
        "M4 5.500h16v13H4zM10.300 9.200v5.600l4.700-2.800z",
      ],
      [
        "sites",
        "Websites",
        "var(--soft)",
        "M10 14a4 4 0 0 0 5.700 0l3-3A4 4 0 0 0 13 5.300l-1 1M14 10a4 4 0 0 0-5.700 0l-3 3a4 4 0 0 0 5.700 5.700l1-1",
      ],
      ["library", "Media Libraries", "var(--soft)", "M5 4.500v15M9.500 4.500v15M13.500 5l5 14.200"],
      [
        "chrome",
        "Chrome Extension",
        "var(--soft)",
        "M4 5.500h16v13H4zM4 9.500h16M7 7.500h.010",
        () => chromeButton(),
      ],
    ],
  ],
  [
    "Spudnik",
    [
      [
        "brain",
        "AI Model",
        "var(--soft)",
        "M9.500 18h5M10.500 21h3M12 3a6 6 0 0 0-3.500 10.900c.700.600 1 1.300 1 2.100h5c0-.8.300-1.500 1-2.100A6 6 0 0 0 12 3z",
      ],
      ["memory", "Memory", "var(--soft)", "M7 3.500h10v17l-5-3.800-5 3.800z"],
      [
        "helpers",
        "External Agents",
        "var(--soft)",
        "M5 8.500h14v10H5zM12 8.500V4.500M9.500 12.500v1.500M14.500 12.500v1.500M2.500 12v3M21.500 12v3",
      ],
      [
        "privacy",
        "Privacy",
        "var(--soft)",
        "M12 3l7.500 3v5.500c0 4.600-3 8-7.500 9.500-4.500-1.500-7.500-4.900-7.500-9.500V6zM9 12l2.200 2.200L15.200 10",
      ],
    ],
  ],
];
let opened = "",
  was = 0;
$("menu").append(
  el("h1", "", "Settings"),
  ...MENU.flatMap(([name, rows]) => {
    const ul = el("ul", "list card");
    ul.append(
      ...rows.map(([key, text, c, d, go]) => {
        const li = el("li"),
          b = el("button", "item"),
          i = el("i"),
          v = el("em");
        i.style.setProperty("--c", c);
        i.innerHTML = `<svg viewBox="0 0 24 24"><path d="${d}"/></svg>`;
        v.id = "is-" + key;
        b.append(i, el("span", "", text), v);
        b.insertAdjacentHTML(
          "beforeend",
          '<svg class="go" viewBox="0 0 24 24"><path d="M9 5l7 7-7 7"/></svg>',
        );
        b.onclick = async () => {
          tick();
          try {
            await (go ? go() : page(key));
          } catch (e) {
            say(e.message);
          }
        };
        li.append(b);
        return li;
      }),
    );
    return [el("h2", "", name), ul];
  }),
);
const stand = (key, text, off) => {
  const v = $("is-" + key);
  v.textContent = text;
  v.classList.toggle("off", !!off);
};
{
  const act = (text, press, bad) => {
      const li = el("li"),
        b = el("button", "item act" + (bad ? " bad" : ""), text);
      b.onclick = () => press(b);
      li.append(b);
      return li;
    },
    ul = el("ul", "list card");
  let sure = 0;
  ul.append(
    act("New Chat", async () => {
      await api("/api/chat/new", {});
      tab("ask");
    }),
    act(
      "Clear Watch History",
      async b => {
        if (Date.now() > sure) {
          sure = Date.now() + 4000;
          b.textContent = "Tap Again to Confirm";
          return setTimeout(() => (b.textContent = "Clear Watch History"), 4000);
        }
        sure = 0;
        await api("/api/sites", { unwatch: true });
        b.textContent = "Clear Watch History";
        say("Watch history cleared");
      },
      true,
    ),
  );
  $("menu").append(ul);
}
// One page of Setup, or its menu again
// At the foot: is this copy as its maker made it?
async function whoseCopy() {
  const said = {
    original: "Original copy, signed by its maker",
    changed: "This copy was changed. The real one is free at couchpilot.smartfront.ai",
  };
  try {
    const { origin } = await api("/api/origin");
    if (said[origin]) $("origin").textContent = said[origin];
  } catch {}
}
function page(key) {
  const pane = $("setup");
  if (key && !opened) was = pane.scrollTop;
  opened = key || "";
  document.querySelectorAll("#setup .sub").forEach(x => (x.hidden = x.id !== key));
  $("menu").hidden = $("credit").hidden = !!key;
  $("up").hidden = !key;
  $("getready").hidden = !!key || !$("getready").left;
  $("letin").hidden = true;
  pane.scrollTop = key ? 0 : was;
}
$("up").onclick = () => page();
// "Settings → Websites" in a message is also the way there.
function settingsNamed(text) {
  const said = text?.match(/Settings (?:→|>) (.+)/)?.[1] || "",
    name = MENU.flatMap(([, rows]) => rows.map(r => r[1])).find(n => said.startsWith(n));
  return name && [text, name];
}
function openSettings(name) {
  tab("setup");
  page();
  [...$("menu").querySelectorAll("button.item")]
    .find(b => b.querySelector("span")?.textContent === name)
    .click();
}
stand("privacy", "Nothing Collected");
function row(text, button, press, small) {
  const li = el("li"),
    d = el("div", "item"),
    s = el("span"),
    b = el("button", "pill", button);
  s.append(el("b", "", text));
  if (small) s.append(el("span", "t13 t2", small));
  b.setAttribute("aria-label", button + " " + text);
  b.onclick = press;
  d.append(s, b);
  li.append(d);
  return li;
}
