// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: the streaming services they pay for ----
function paid(r) {
  if (!r.paid) return;
  const have = r.services || r.paid;
  stand("services", have.length || "None");
  $("paid").replaceChildren(
    ...r.paid.map(p => {
      const li = el("li"),
        b = el("button", "item");
      b.append(el("span", "", p));
      b.insertAdjacentHTML(
        "beforeend",
        '<svg viewBox="0 0 24 24"><path d="M5 12.500l4.500 4.500L19 7.500"/></svg>',
      );
      b.setAttribute("aria-pressed", have.includes(p));
      b.onclick = async () => {
        tick();
        shelved = 0;
        paid(
          await api("/api/sites", {
            services: r.paid.filter(x => (x === p ? !have.includes(p) : have.includes(x))),
          }),
        );
      };
      li.append(b);
      return li;
    }),
  );
}
