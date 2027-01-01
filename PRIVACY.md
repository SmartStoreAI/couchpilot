# Privacy

**We don't collect your data.** No account, ads, tracking or analytics.

Last updated: January 1, 2027

## Stored on your Mac

- Watch history
- Spudnik chats
- Settings, saved websites and playlists
- Paired devices
- Media server sign-ins
- For sites that play only in their own player: up to an hour of the video, and the next episode, deleted 30 minutes after it leaves the TV
- Subtitles of videos from websites, deleted after two days

Location: `~/.local/state/tv`. Speech recognition runs on your Mac. Audio is never uploaded.

**Delete everything:** run `uninstall.sh --everything`.<br>
**Delete part of it:** use **Clear Watch History** or **New Chat** in the app.

## Sent to your AI provider

Spudnik uses your own Claude (Anthropic), Codex (OpenAI) or Antigravity (Google) account. When you use him, your provider receives:

- Your messages
- Screenshots of the TV
- Dialogue from scenes you ask about
- Captions to translate, and the title
- Your saved websites, streaming services and media libraries
- What you asked him to remember
- The last 12 things you watched
- The last few chat messages, when you switch providers

Your provider's privacy policy applies. If you don't set up AI, nothing is sent.

## Sent to other services

Your Mac connects to these services directly. Each one can see your IP address.

| Service | Data | When |
|---|---|---|
| anilist.co, tvmaze.com, en.wikipedia.org | Search words, or a video's title | You search, open Search, or add to your playlist |
| anilist.co, tvmaze.com, wikimedia.org | Cover image requests | A cover first appears |
| archive.org | Search words and the film you play | You use the Internet Archive |
| itunes.apple.com, mzstatic.com (Apple) | App icon requests | You first open Apps |
| plex.tv | Your sign-in | You connect Plex |
| Your Jellyfin or Plex server | What you play and your position | You connect a server |
| youtube.com, ytimg.com (Google) | The link, and cover image requests | You add a YouTube video to your playlist |
| Websites you add or play from | The same data as in a browser, and your search words | You search or ask Spudnik for a title, play a video from them, or paste a link to one. CouchPilot also visits them now and then to learn how their search works |
| Tailscale | Encrypted traffic | You turn on Away From Home |
| huggingface.co | Speech model download | You first use captions or ask what was said |
| filters.adtidy.org (AdGuard), raw.githubusercontent.com (GitHub) | Ad-block list downloads | Once a day, when Spudnik opens a website |
| dl.google.com (Google) | Tool download | You connect Screen Access |
| couchpilot.smartfront.ai (hosted by Vercel) | Page and download requests | You visit the website or install |
| astral.sh, ffmpeg.martin-riedl.de, claude.ai, chatgpt.com, antigravity.google | Tool downloads | You install CouchPilot or connect an AI |

Apps on your TV, such as YouTube and Netflix, have their own privacy policies.

## Website sign-ins

- You sign in on the website's own page. CouchPilot does not see or store your password.
- Cookies are stored on your Mac, in a folder only your account can open. CouchPilot does not encrypt them. Keep FileVault on.
- Your AI provider never receives them.
- **Sign Out**, or removing the site, deletes them.
- When a site checks that you are a person, your paired phones show that page so that you can tap it yourself.
- **Use Chrome Sign-In** copies cookies and site data for that one site from Chrome. It does not copy your Google account or other sites.

## Chrome extension

- Optional.
- Detects video streams on pages you open. The list stays in Chrome's memory until you quit Chrome.
- Sends a video only to CouchPilot on the same Mac.
- Spudnik can open only websites you added.
- Data is never sold, shared or used for ads.

## Shared access

- **Paired phones** can control the TV, use Spudnik and see your watch history.
- **Movie Night guests** can vote and enter a name and a mood. Moods are sent to your AI provider.

## Verify

- Watch connections with a network monitor such as Little Snitch.
- Automated tests fail if the code contains an address that is not listed here.

## Changes and questions

Changes are posted here and in the app first. For questions, open an issue on CouchPilot's GitHub page.
