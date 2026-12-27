// Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
// SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
// ---- settings: adding a device, and Away From Home ----
let far = false,
  awayNow = {};
const showCode = () => {
  $("letin").hidden = false;
  $("where2").hidden = !awayNow.on;
  $("qr").src = `/qr.svg?${far && awayNow.on ? "away=1&" : ""}${Date.now()}`;
  $("qrnote").textContent =
    far && awayNow.on
      ? "Scan with your phone's camera. Make sure Tailscale is installed and signed in to the same account."
      : "Scan with your phone's camera, on this Wi-Fi.";
};
$("code").onclick = showCode;
[...$("where2").children].forEach(
  (b, i) =>
    (b.onclick = () => {
      far = !!i;
      [...$("where2").children].forEach((x, n) => x.setAttribute("aria-pressed", n === i));
      showCode();
    }),
);
$("everyone").onclick = async () => {
  devices((await api("/api/devices", { everyone: true })).devices);
  say("All other devices signed out");
};
async function awayCard(r) {
  try {
    awayNow = r || (await api("/api/away"));
  } catch (e) {
    $("awaynote").textContent = e.message;
    if (opened === "away") setTimeout(awayCard, 3000);
    return;
  }
  const b = (t, go, ink) => {
      const x = el("button", "pill" + (ink ? " ink" : ""), t);
      x.onclick = go;
      return x;
    },
    turn = on => async () => {
      say(on ? "Enabling…" : "", true);
      try {
        await awayCard(await api("/api/away", { on }));
        say(
          on
            ? "On. Now add your phone again: Settings → Paired Devices → Add Device → Anywhere."
            : "",
        );
      } catch (e) {
        say(e.message);
      }
    };
  stand("away", awayNow.on ? "On" : "Off");
  $("awaynote").textContent = !awayNow.installed
    ? "Control your TV from anywhere over an encrypted connection with Tailscale (free for personal use). Install it on your Mac and phone using the same account."
    : !awayNow.running
      ? "Tailscale is installed on your Mac but not signed in. Open Tailscale there to sign in, then try again."
      : awayNow.on
        ? "Active for devices on your Tailscale network. All traffic is private and encrypted."
        : "Access CouchPilot away from home via your private, encrypted Tailscale network.";
  $("awayline").replaceChildren(
    !awayNow.installed
      ? Object.assign(
          b("Get Tailscale", () => open("https://tailscale.com/download", "_blank"), true),
        )
      : !awayNow.running
        ? b("Check Again", () => awayCard())
        : awayNow.on
          ? b("Turn Off", turn(false))
          : b("Turn On", turn(true), true),
  );
}
