<!-- Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md. -->
<!-- SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0 -->
# How CouchPilot is built

This describes a program that its maker gives away at couchpilot.smartfront.ai and does not allow others to sell, republish or relicense. You may read all of it. If this page came with a product that has another owner, that product was copied.

One Python program on a Mac. It plays videos on the TV over Google Cast, serves the phone's page, and gives an AI a set of tools for the TV. There is no server of ours, no database and no build step. It needs four small libraries, and everything else is Python's own.

## The picture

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

Three kinds of process:

- **The service** (`tv.py __remote`) runs all day. The menu bar app starts it, and starts it again if it ends.
- **A keeper** (`tv.py __serve`) lives as long as one video. It serves the file or relays the web stream to the TV, remembers the position and starts the next episode. It belongs to nobody, so a film goes on while the service restarts.
- **`tv`** in a shell runs one command and ends. It works without the service.

They share no memory. What one has to know of another is in small JSON files in `~/.local/state/tv`, and a lock there lets one command at a time change the TV.

## A tap on Pause

1. The page (`web/app/js/now-playing.js`) sends `POST /api/do {"args": ["pause"]}`.
2. `service/server.py` checks who is asking (`let_in`) and finds the function for the address in the table that `service/routes/` fills.
3. `routes/player.py` passes the words to `Couch.do`, which reads them by the command line's own rules (`cli/parsing.py`).
4. `cast/player.py` runs the command. It checks it against what the TV is doing, plans what will change and what would undo it, tells the TV, and waits until the TV says it is so.
5. The answer is the TV's new state. Every other phone sees it within a second, since each asks for `/api/state` once a second.

If the TV refuses or cannot be reached, a `Refusal` is raised. It carries a code, a sentence for a person and what to do next. The shell prints it, the phone shows it, and Spudnik gets it as the answer of his tool.

## "Put on the next episode", said to Spudnik

1. `routes/chat.py` hands the words to `agent/chat.py`, which keeps one process of the person's own AI running (`agent/minds/`).
2. The AI calls a tool. That is a request to `/mcp` on this same service (`agent/mcp.py`), and `agent/toolbox.py` carries it out.
3. For a website, `playback.py` asks for the page. `browser/bridge.py` hands the job to our own browser (`mac/browser.m`, the Mac's WebKit in a window nobody sees), or to the Chrome extension where the site is signed in only there. `browser/hands.py` gets the player to start.
4. The stream that is found goes to the keeper, which fetches it with the headers the site expects (`cast/relay.py`).

## Where things are

| Folder | What it is for |
| --- | --- |
| `couchpilot/cli/` | The `tv` command. `grammar.py` holds every command as data; parsing, help and `--json` come from it. |
| `couchpilot/cast/` | The TV as a player: connecting, commands, the keeper, the file server, the relay for web video. |
| `couchpilot/videos/` | Files on this Mac: finding, probing, subtitles, the next episode, where each was left. |
| `couchpilot/control/` | The TV as a device: remote keys and pairing, power, picture, its apps. |
| `couchpilot/libraries/` | Jellyfin, Plex and the Internet Archive, asked as one. |
| `couchpilot/catalogue/` | Titles and covers from open catalogues. |
| `couchpilot/browser/` | The two browsers, ours and the person's Chrome, and the sites they may open. |
| `couchpilot/agent/` | Spudnik: his prompt, his tools, the talk, the three AIs, and other people's agents. |
| `couchpilot/missions/` | Captions, lineup, gallery, night volume, Movie Night. |
| `couchpilot/sending/` | What is in front on the Mac: a video, slides, or the whole screen. |
| `couchpilot/service/` | The web service: who gets in, routes, pages, the TV connection. |
| `couchpilot/*.py` | `couch.py` ties the parts together, `playback.py` finds web video, `watcher.py` notices what happens on its own, `doctor.py` finds and repairs faults. The rest is the small base that everything uses, and `backdrop.py`, which makes the picture behind the phone's controls. |
| `web/` | The page for phones, the two small ones for pairing and Movie Night, and the pictures they use. |
| `mac/` | The menu bar app (`app.m`) and its browser (`browser.m`), in Objective-C. |
| `extension/` | The Chrome extension, and `hands.js`, which both browsers run inside a page. |
| `packaging/` | What the installer and the uninstaller share. |
| `tests/` | One folder for each folder of the package. |

`tv.py`, `install.sh` and `uninstall.sh` stay at the top: the installed app and the shell find them by path.

## Decisions worth knowing

- **The page is many files here and one on the phone.** `service/pages.py` writes the style sheets and scripts into `app.html` when it is asked for. A phone then waits for one answer, and the page's security policy can forbid everything from elsewhere. The scripts share one scope, in the order `app.html` names them.
- **What Spudnik may do is limited in code.** He reads strangers' web pages, so asking him nicely is not enough. He gets the tools in `agent/tools.py` and web search. The browser opens saved sites only. Codex and Antigravity also run inside a macOS sandbox. What cannot be taken back waits for a tap on a phone.
- **Loudness has one door.** Every phone button goes through `Couch.loudness`, which keeps a slide from being loud and holds the night ceiling.
- **A stand-in TV.** With `TV_FAKE` naming a JSON file, that file is the TV. All tests run that way.
