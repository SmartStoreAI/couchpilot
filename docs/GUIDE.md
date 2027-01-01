<!-- Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md. -->
<!-- SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0 -->
# Guide

[Setup](#setup) · [Screen Access](#screen-access) · [Use](#use) · [Remote access](#remote-access) · [Troubleshooting](#troubleshooting)

## Setup

Open **Settings** and complete **Finish Setup**. If macOS asks for access to your folders or local network, choose **Allow**.

| Step | What to do |
|---|---|
| **TV** | Choose your TV |
| **Remote** | Enter the code shown on your TV |
| **Phone** | Scan the QR code |
| **AI** (optional) | Choose Claude, Codex or Antigravity, then sign in |
| **Chrome extension** (optional) | Install it to cast from Chrome |
| **Screen Access** (optional) | Let Spudnik see the TV's screen. See below |

- To add a website: press the CouchPilot TV button on it in Chrome, ask Spudnik for it, or use **Settings > Websites**. Press **Sign In** if it needs an account. Add a note to tell Spudnik how the site works, for example "Use server 2".
- Spudnik and **Search** look on all of your websites at once, by a title's other names too. A new website takes a minute or two to learn. If one can't be searched, the app names it.
- AI use counts towards your own plan. Claude also accepts an Anthropic API key.
- For sites that use **Sign in with Google**: sign in to the site in Chrome, then choose **Use Chrome Sign-In**.

## Screen Access

Optional. Uses Android's USB debugging or Wireless debugging over your network. No cable needed.

| Needs Screen Access | Works without it |
|---|---|
| Reading menus and TV settings | Casting and the remote |
| Searching by sight inside apps such as YouTube | Opening apps and titles |
| Questions about what a TV app is showing | Questions about videos you cast |
| Picture settings (TCL) | Captions, scene search, Movie Night, volume, sleep timer |

1. On your TV: **Settings > System > About**. Select **Android TV OS build** 7 times.
2. **Settings > System > Developer options**. Turn on **USB debugging**, and **Wireless debugging** if your TV has it.
3. In CouchPilot: **Settings > Screen Access > Connect**.
4. If your TV asks, select **Always allow**, then **OK**. If CouchPilot asks for a code: on your TV, open **Wireless debugging > Pair device with pairing code** and enter it.

- Menu names vary by brand. Older TVs: **Settings > Device Preferences > About > Build**.
- The first time, CouchPilot downloads [Android Platform-Tools](https://developer.android.com/tools/releases/platform-tools) from Google (17 MB), under [Google's terms](https://developer.android.com/studio/terms).
- To remove access, turn off debugging on your TV.

## Use

### Cast from your Mac

Press **Control-Option-T**, or tap the **laptop** icon on your phone. Press again to stop.

| On your Mac | On your TV |
|---|---|
| Video | Plays in full quality from the same position |
| YouTube or a streaming title | Opens in the TV's own app |
| Photos or PDF | Full screen. Change pages from your phone |
| Anything else | Your whole screen |

First time: choose **Allow**, then turn on CouchPilot in **System Settings > Privacy & Security > Accessibility** (on macOS 27: **Device Control and Data Access**). Screen mirroring needs it.

### Cast from Chrome

1. Start the video.
2. Click **CouchPilot TV** in the toolbar.
3. Choose **Play on TV**. A new website is added to your list. For YouTube and streaming services, choose **Open on TV**.

Some sites play only in their own player. CouchPilot then opens the page in a second tab in Chrome and sends what plays there. Leave Chrome open until the video ends. Starting and skipping take about 15 seconds. It plays faster there than on the TV, so the rest of an episode is soon ready. The picture is as sharp as in Chrome; some sites lower it when an ad blocker is on.

Netflix, Disney+ and other protected services play only in their TV apps.

### Subtitles

When a video comes with subtitles, in Plex or Jellyfin, beside a file on your Mac or on a website, they start with it. Tap **CC** on what is playing to turn them off. Videos from websites often have several languages: tap **CC** to choose one, or ask Spudnik. Your choice is used for the next videos too.

Some websites have the subtitles in the picture. Those can't be changed. For a video without any, use **Live Captions** in Missions.

### Playlist

Open it with the playlist button on what is playing. It holds videos from websites, YouTube, your media libraries and your Mac.

- **Add:** tap **+** in Search or on Spudnik's cards, choose **Add to Playlist** in Chrome, ask Spudnik, or type a name or paste a link at the bottom of the playlist. A YouTube playlist link adds up to 100 videos.
- **Add the Next Episodes:** adds the rest of the show you are watching.
- **Play:** tap any video. **Reorder:** drag its handle. **Remove:** swipe left. **Undo** brings it back.
- **Save:** keeps a copy under a name. Saved playlists are at the bottom, and in Search.

If you put on something else, the playlist waits. Tap **Play** to continue. In the YouTube app, a video you choose near the end of another one can be taken for autoplay; the playlist then goes on.

### Play a file

- In Downloads, Movies, Desktop or Documents: find it under **Search** on your phone.
- Anywhere else: drop it on CouchPilot in Applications.

### Remote

Swipe to move. Tap to select. Hold for more options. The menu bar icon on your Mac opens the same controls.

### Media libraries

Connect Jellyfin or Plex under **Settings**. Titles appear under **Search**. Playback position syncs with the server.

### Search

Includes your libraries, popular anime, and free classic films from the Internet Archive.

### Picture settings

Ask Spudnik, for example "make it better for movies". Approve the changes on your phone. Say "undo" to restore them.

- TCL TVs with Google TV only.
- SDR and HDR have separate settings. Ask while the video is playing.

### Captions

- Speech recognition runs on your Mac. Audio is never uploaded.
- First use downloads about 335 MB.
- Languages: English, Vietnamese, Japanese, Korean, Chinese, Arabic, French, German, Spanish, Italian, Portuguese, Dutch, Polish, Greek.

### Movie Night

Start it from your phone. Guests scan the QR code and vote.

### AI agents

Create a key for Claude Code, Codex, Antigravity or any MCP agent under **Settings**.

## Remote access

1. Install [Tailscale](https://tailscale.com/download) on your Mac and phone.
2. Turn on **Away From Home** under **Settings**.

## Troubleshooting

| Problem | Fix |
|---|---|
| **Video stopped** | Wait a few seconds. Then press **Resume**, or ask Spudnik to fix it |
| **A site asks if you are human** | Tap its box in the picture on your phone, or in the window on your Mac. Spudnik continues by himself |
| **A site has no video, or shows ads** | Ads are blocked automatically. If a player needs them, Spudnik opens the page again without blocking |
| **Phone can't turn on the TV** | On the TV: **Settings > System > Power & Energy > Energy Modes > Optimized**. Names vary by brand. Uses slightly more power |
| **TV not found** | Check that the TV is on and on the same network. On your Mac: **System Settings > Privacy & Security > Local Network**, turn on CouchPilot |
| **Spudnik can't see the TV** | Set up [Screen Access](#screen-access). Netflix and other protected video always appears black |
| **Not running after a restart** | Log in to your Mac and wait a few seconds |
| **Chrome extension is outdated** | Press reload on **CouchPilot TV** at `chrome://extensions` |

Still stuck? [Open an issue](https://github.com/SmartStoreAI/couchpilot/issues) with the steps, your TV model and your macOS version.
