# CouchPilot TV

**An AI agent that runs your TV.** Free for Mac and Google TV.

[Website](https://couchpilot.smartfront.ai) · [Install](#install) · [Guide](docs/GUIDE.md) · [Privacy](PRIVACY.md) · [Security](SECURITY.md) · [Support](#support)

![CouchPilot on three phones: settings, the TV remote, and Movie Night](docs/picture.jpg)

## Features

- **AI agent:** ask Spudnik for a movie, a scene or a setting.
- **One app:** streaming apps, Plex, Jellyfin, your own videos and your websites.
- **Cast from your Mac:** videos, photos, PDFs or your whole screen. Press Control-Option-T.
- **Playlist:** videos from websites, YouTube, your libraries and your Mac in one list. Reorder, shuffle, repeat and save.
- **Ad blocking:** on the websites Spudnik opens for you.
- **Phone remote:** scan a QR code. No app to install.
- **Subtitles:** the ones a website has, in every language it has.
- **Live captions:** translated into your language.
- **Movie Night:** up to 12 people vote on what to watch.
- **MCP:** control the TV from Claude Code, Codex, Antigravity or any MCP agent.

AI features need a Claude, Codex or Antigravity account. The remote and casting work without one.

## Requirements

| | |
|---|---|
| **Mac** | macOS 13 or later, Apple silicon or Intel |
| **TV** | Google TV, Android TV or Chromecast |
| **Network** | Mac and TV on the same network |
| **USB or Wireless debugging** (optional) | Lets Spudnik see the TV's screen. Needed for menus, TV settings, searching inside apps such as YouTube, and picture settings. [How to turn it on](docs/GUIDE.md#screen-access) |

## Install

Turn on your TV. Paste this in Terminal:

```
curl -fsSL https://couchpilot.smartfront.ai/install | sh
```

No admin password needed. [View the install script](https://couchpilot.smartfront.ai/install).

Next: [set up your TV and phone](docs/GUIDE.md#setup).

<details>
<summary>Manual install</summary>

1. Download and unzip [CouchPilot.zip](https://couchpilot.smartfront.ai/CouchPilot.zip). Optional: [verify the signature](SECURITY.md#verify-your-copy).
2. In Terminal, run `sh install.sh` from the CouchPilot folder.

From source: install Apple's command line tools first with `xcode-select --install`.

</details>

### Update

Run the install command again. Your settings are kept.

### Uninstall

```
sh ~/CouchPilot/uninstall.sh --everything
```

- To keep your settings, leave out `--everything`.
- Remove the Chrome extension at `chrome://extensions`.
- uv and your AI tools are not removed.

## Privacy

**No data collection. No account, ads or tracking.**

| Data | Where it goes |
|---|---|
| Watch history, chats, settings, sign-ins | Stored on your Mac |
| Requests to Spudnik, TV screenshots, captions to translate, recent watch history | Your AI provider |
| Search words | Movie databases |

Full list: [PRIVACY.md](PRIVACY.md). Security limits: [SECURITY.md](SECURITY.md).

## Support

- [Troubleshooting](docs/GUIDE.md#troubleshooting)
- [Report a bug or request a feature](https://github.com/SmartStoreAI/couchpilot/issues)
- [Report a security issue privately](SECURITY.md#report-a-security-issue)

## Development

- [Architecture](docs/ARCHITECTURE.md)
- [Contributing](CONTRIBUTING.md)

## Credits

Ad-block lists, downloaded from their makers: [AdGuard Base filter](https://github.com/AdguardTeam/AdguardFilters) with [EasyList](https://easylist.to/), [ABPVN](https://github.com/abpvn/abpvn), [hostsVN](https://github.com/bigdargon/hostsVN).

## License

**Free for personal use. Not for sale. Not open source.**

You may read the code and change your own copy at home. You may not sell, publish or rebrand it. See [COMMERCIAL.md](COMMERCIAL.md) and the [PolyForm Strict License 1.0.0](LICENSE.md).

If you paid for CouchPilot, you were cheated. It is free at [couchpilot.smartfront.ai](https://couchpilot.smartfront.ai).

CouchPilot TV by **Kanata Juichiro | SmartFront AI**.
