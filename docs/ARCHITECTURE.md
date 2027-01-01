<!-- Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md. -->
<!-- SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0 -->
# Architecture

**License:** CouchPilot is free from couchpilot.smartfront.ai and is not open source. Its maker does not allow others to sell, republish or relicense it. A product with another owner that includes this page is an unauthorized copy.

- One Python program on a Mac
- Plays video over Google Cast, serves the phone app, and gives an AI agent tools for the TV
- No remote server, database or build step
- Four Python dependencies

## Overview

```mermaid
flowchart LR
  phone["Phone<br/>web/app"] --> service
  mac["Menu bar app<br/>mac/app.m"] -- starts, shows the page --> service
  chrome["Chrome extension<br/>extension/"] <-- jobs and streams --> service
  shell["tv, in a shell<br/>cli/"] --> player
  subgraph one["The service: tv.py __remote"]
    service["service/<br/>gate and routes"] --> couch["couch.py<br/>the living room"]
    ai["Claude, Codex<br/>or Antigravity"] <-- tools over MCP --> service
    couch --> player["cast/player.py<br/>play, pause, seek"]
    couch --> remote["control/<br/>keys, power, picture"]
  end
  player -- "play this address" --> tv["The TV"]
  remote --> tv
  player -- starts --> keeper["The keeper<br/>one process for each video"]
  keeper <-- "the video itself" --> tv
```

Processes:

- **The service** (`tv.py __remote`) runs continuously. The menu bar app starts and restarts it.
- **A keeper** (`tv.py __serve`) runs for one video. It serves the file or relays the web stream, saves the position and starts the next episode. It is independent of the service, so playback continues during a service restart.
- **`tv`** in a shell runs one command and exits. It does not need the service.

Processes share state through JSON files in `~/.local/state/tv`. A lock allows one TV command at a time.

## Example: Pause

1. The page (`web/app/js/now-playing.js`) sends `POST /api/do {"args": ["pause"]}`.
2. `service/server.py` authenticates the request (`let_in`) and looks up the route registered in `service/routes/`.
3. `routes/player.py` passes the arguments to `Couch.do`, which parses them with the CLI parser (`cli/parsing.py`).
4. `cast/player.py` checks the TV's state, plans the change and its undo, sends the command and waits for confirmation.
5. The response is the new TV state. Other phones poll `/api/state` once a second.

Errors raise a `Refusal` with a code, a message and a next step. The shell, the phone and Spudnik's tools all return it.

## Example: "Put on the next episode"

1. `routes/chat.py` passes the message to `agent/chat.py`, which runs the user's own AI in one process (`agent/minds/`).
2. The AI calls a tool through `/mcp` (`agent/mcp.py`). `agent/toolbox.py` runs it.
3. For websites, `playback.py` requests the page. `browser/bridge.py` uses the built-in browser (`mac/browser.m`, hidden WebKit), or the Chrome extension if the site is signed in only there. `browser/hands.py` starts the player.
4. The keeper relays the stream with the headers the site expects (`cast/relay.py`).
5. `browser/search.py` looks for a title on every saved website at once. It learns how each is searched, and proves it with a title that is there and a word that is not.
6. Some sites give their video only to their own player. Then the page plays in Chrome, `browser/showing.py` takes the picture and sound of its player and cuts them into pieces, and the keeper relays those.

## Folders

| Folder | Contents |
| --- | --- |
| `couchpilot/cli/` | The `tv` command. `grammar.py` holds every command as data; parsing, help and `--json` come from it. |
| `couchpilot/cast/` | Playback: connection, commands, keeper, file server, web video relay. |
| `couchpilot/videos/` | Local files: search, probing, subtitles, next episode, saved positions. `tracks.py`: a website's subtitles, found in its page or its stream. |
| `couchpilot/control/` | TV control: remote keys, pairing, power, picture, apps. |
| `couchpilot/libraries/` | Jellyfin, Plex and the Internet Archive behind one interface. |
| `couchpilot/catalogue/` | Titles and covers from public catalogues. |
| `couchpilot/browser/` | The built-in browser, Chrome, and the list of allowed sites. |
| `couchpilot/agent/` | Spudnik: prompt, tools, chat, AI providers, external agents. |
| `couchpilot/missions/` | Captions, the playlist, gallery, night volume, Movie Night. |
| `couchpilot/sending/` | Casting from the Mac: video, slides or the whole screen. |
| `couchpilot/service/` | Web service: authentication, routes, pages, TV connection. |
| `couchpilot/*.py` | `couch.py`: main controller. `playback.py`: web video. `watcher.py`: TV events. `doctor.py`: diagnosis and repair. `backdrop.py`: phone background image. The rest: shared helpers. |
| `web/` | Phone app, pairing page, Movie Night page, images. |
| `mac/` | The menu bar app (`app.m`) and its browser (`browser.m`), in Objective-C. |
| `extension/` | Chrome extension, and `hands.js`, which runs inside pages in both browsers. |
| `packaging/` | Shared installer and uninstaller code, packaging and signing. |
| `tests/` | Mirrors the package folders. |

`tv.py`, `install.sh` and `uninstall.sh` must stay in the root folder. The installed app and the shell use their paths.

## Design decisions

- **Single page.** `service/pages.py` inlines styles and scripts into `app.html`. One request loads the app, and the security policy blocks all outside resources. Scripts share one scope and load in the order listed in `app.html`.
- **Spudnik's limits are enforced in code.** He can use only the tools in `agent/tools.py` and web search. The browser opens saved sites only. Codex and Antigravity run in a macOS sandbox. Irreversible actions need approval on a phone.
- **One volume path.** Every phone button uses `Couch.loudness`, which limits sudden increases and applies the night limit.
- **Fake TV for tests.** Set `TV_FAKE` to a JSON file path. All tests use it.
