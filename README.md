# CouchPilot

![CouchPilot on three phones: its settings, the TV remote while a film plays, and Movie Night](docs/picture.jpg)

**Free for you and your loved ones. Not for sale, and not to be republished,** also not under another name: [what you may do](COMMERCIAL.md). Did somebody sell it to you? You were cheated; the real one is free at [couchpilot.smartfront.ai](https://couchpilot.smartfront.ai). [How to tell that a copy is real](SECURITY.md).

CouchPilot puts videos from your Mac or from Chrome onto your TV in full quality and turns your phone into the TV's remote. Its pilot is Spudnik, a potato. Ask him what is happening on screen, or what to watch next.

You need a Mac with macOS 13 or later and a TV with Google TV, Android TV or a Chromecast, both on the same Wi-Fi.

## Install

Turn your TV on, open **Terminal** on your Mac (press Command and Space, type `Terminal`, press Return), paste this line and press Return:

```
curl -fsSL https://couchpilot.smartfront.ai/install | sh
```

Or do it by hand:

1. Turn your TV on. Download `CouchPilot.zip` and unzip it.
2. Open **Terminal**: press Command and Space, type `Terminal`, press Return.
3. Type `sh` and a space, drag the file `install.sh` from the CouchPilot folder into the window, and press Return.
4. It lists what your Mac is missing. Press Return to fetch it.

If you cloned the code instead, install Apple's command line tools first (`xcode-select --install`), then run `sh install.sh`: the ready-made program is only in the zip.

When macOS asks whether Terminal or CouchPilot may open a folder such as Downloads or Documents, or find devices on your network, choose **Allow**. You can delete the download afterwards.

CouchPilot then opens. Under **Settings**, its **Finish Setup** list does the rest:

- **Your TV:** choose it, if it has not been found already.
- **The remote:** type in the code your TV shows.
- **Your phone:** scan the code with its camera.
- **An AI for Spudnik (optional):** choose Claude, Codex or Antigravity. CouchPilot installs it from its maker if it is missing, and you sign in with your own account. Everything he does counts towards your plan; for Claude you can use an Anthropic key instead. Without a brain you still have the remote, search, your libraries, the Chrome button and your own videos.
- **Your websites (optional):** add a site under **Websites**. If it needs an account, press **Sign In**: the site opens in a window on your Mac, and you sign in there once. If you use **Sign in with Google**, sign in to the site in Chrome and choose **Use Chrome Sign-In**: Google doesn't allow signing in inside other apps, so the extension brings your sign-in for that one site over.
- **The Chrome extension (optional):** adds a button that sends the video on a page in Chrome to your TV, and brings your website sign-ins over.

## Use it

- **On the Mac:** CouchPilot sits in the menu bar. Click it for the same remote, search and settings as on your phone. Right-click to send what is in front of you, or to quit.
- **Whatever is in front of you:** press **Control-Option-T** on the Mac, or tap the **laptop** at the top of the app on your phone. A video goes over in full quality at the same second, YouTube and streaming titles open in the TV's own app, and photos or a PDF go up page by page, turned from your phone. For anything else your whole screen goes over, with your monitor still in use; press again to stop. The first time, macOS asks: choose **Allow**, and turn on CouchPilot under **System Settings, Privacy & Security, Accessibility**, which it needs to start Screen Mirroring for you.
- **A video on a website:** start it in Chrome, click **CouchPilot TV** in the toolbar, then **Play on TV**. On YouTube and the streaming services, **Open on TV** opens the same title in the TV's own app.
- **A video on your Mac:** pick it on your phone under **Search**, if it is in Downloads, Movies, Desktop or Documents. From anywhere else, drop it on CouchPilot in Applications.
- **Your own library:** connect a Jellyfin or Plex server under **Settings**. Its films and shows appear under **Search**, start where you left off, and stay in step with the server.
- **The picture:** ask Spudnik to "make it better for movies", brighter, or without the soap opera look. Your phone shows the whole list, you say yes once, and he sets it. "Undo" puts it back. This works on TCL TVs with Google TV. Ordinary and HDR video keep separate settings, so ask while the film is on.
- **What to watch:** **Search** also shows good anime of the season and of all time, and classic films from the Internet Archive that are free for everyone.
- **The remote:** swipe to move, tap to select, hold for more options.
- **Movie Night:** guests scan one code and vote on what to watch.
- **Your AI agents:** the other way round: under **Settings**, give Claude Code, Codex, Antigravity or any other agent that speaks MCP a key of its own. Then you can ask it to pause the TV when your build fails.

Netflix, Disney+ and other protected services play in their own apps on the TV, not as a video sent from Chrome; the remote works there.

**Away from home (optional):** with [Tailscale](https://tailscale.com/download), your own private network, your phone can reach CouchPilot from anywhere. Install it on your Mac and your phone, then turn on **Away From Home** under **Settings**.

## What is protected, and what is not

**Protected**

- Each code lets in one device, once, within ten minutes. Ten wrong codes stop new devices for five minutes.
- Your other devices are told when a new one joins. You can remove one, or use **Sign Out All Others**. A device that has not been used for 90 days is forgotten.
- Movie Night guests can only vote and say what they are in the mood for.
- Another AI agent can only play, pause and find things, unless you let it see the screen. While you are watching it has to ask before it puts on something else, and it cannot go above volume 40. It cannot use your Chrome or read your chats with Spudnik.
- Spudnik cannot read your files or run commands on your Mac. He is given the TV and web search only, and Codex and Antigravity also run inside a macOS sandbox that keeps them from your files. On the web he opens only the sites you add, and he never sees your password.
- The remote recognizes your TV and sends nothing to another device in its place.
- Away From Home is encrypted, and only your own Tailscale devices can reach it.

**Not protected**

- On your home Wi-Fi, the page on your phone is not encrypted. Do not use it on a public network without Tailscale.
- Any device you pair can control the TV and talk to Spudnik on your plan.
- On the sites you add, Spudnik is signed in as you. Do not add your bank or your email.
- A clever web page could still try to mislead him. He asks you before pressing OK in shops and settings, but keep an eye on what he does.

**What leaves your Mac**

We don't collect your data: no account, no ads, no tracking. The full policy is in [PRIVACY.md](PRIVACY.md).

- To the AI you chose (Anthropic, OpenAI or Google), under your account: what you write to Spudnik, the pictures and words he looks at, and the captions he translates; also your saved websites, services, libraries and preferences, and the last twelve things you watched, so that he knows what you like. If you switch to another AI, it gets the last few messages of your chat. Speech is written down on your Mac, never sent as sound. The first time, that downloads about 335 MB. It knows English, Vietnamese, Japanese, Korean, Chinese, Arabic, French, German, Spanish, Italian, Portuguese, Dutch, Polish and Greek.
- To AniList, TVmaze, Wikipedia and the Internet Archive: the words you type in Search.
- To plex.tv, only if you add Plex: the sign-in. The keys to your servers stay in a file on your Mac that only you can read; phones, the TV and Spudnik never get them.
- To Apple's App Store: a request for the icons of the TV's apps.

## If something is wrong

- **A video stopped.** It usually comes back by itself. If not, press **Resume** on your phone, or tell Spudnik: he can find out what broke and put it right.
- **Your phone cannot turn the TV on.** Many TVs leave the network when they are off. On the TV open **Settings, System, Power & Energy, Energy Modes** and choose **Optimized** (the names differ between makers; look for networked standby). It uses a little more power. The TV has to have been on once with CouchPilot running.
- **It cannot find the TV.** Check that the TV is on and on the same Wi-Fi. Then look in System Settings, Privacy & Security, Local Network, and turn CouchPilot on.
- **It is gone after a restart.** Log in to your Mac; it starts a few seconds later.
- **You got a newer version.** Unzip it and run the same line again. Your settings are kept. Then press the reload arrow on **CouchPilot TV** at `chrome://extensions`.

## Remove it

Paste this in Terminal. Leave out `--everything` to keep what it remembers.

```
sh ~/CouchPilot/uninstall.sh --everything
```

It also takes CouchPilot out of Claude, Codex or Antigravity, if you had added it there. Then remove **CouchPilot TV** at `chrome://extensions`. uv, and any AI you connected, stay on your Mac in case other programs use them.

---

## How it is built

A Python program on your Mac, a web page without a build step, a small menu bar app and a Chrome extension. [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) shows the parts and how a tap on your phone reaches the TV. [CONTRIBUTING.md](CONTRIBUTING.md) says how to try a change and run every check with one command.

## License

CouchPilot is free for personal and other noncommercial use, under the [PolyForm Strict License 1.0.0](LICENSE.md). You can read all of its code, but it is not open source: publishing it, a changed version, or anything built from it needs a [written license](COMMERCIAL.md).

The names CouchPilot and Spudnik, the character and the logo are not part of the license. Give your own version a name of its own.

CouchPilot by **Kanata Juichiro | SmartFront AI**.
