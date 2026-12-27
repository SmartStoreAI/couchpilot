# Privacy

**We don't collect your data. We're not interested in it.** Nothing comes back to us. CouchPilot has no account, no ads, no tracking and no server that hears from it.

Last updated: December 26, 2026

## What stays on your Mac

Your watch history, Spudnik chats, settings, saved websites, paired devices and media server sign-ins live in one folder on your Mac: `~/.local/state/tv`. Speech turns to text on your Mac. The audio never leaves.

Run `uninstall.sh --everything` to delete all of it. In the app, **Clear Watch History** (with where you left each video) and **New Chat** clear those parts alone.

## What goes to the AI you choose

Spudnik uses your own Claude (Anthropic), Codex (OpenAI) or Antigravity (Google) account. When you ask him something, that company gets your message, pictures of the TV he looks at, what was said in a scene you ask about, and the captions he translates with the title of the film. So that he knows what you like, it also gets your saved websites, the services and libraries you have, what you told him to remember, and the last twelve things you watched. If you switch to another AI, it gets the last few messages of your chat, to carry on from there. Nothing passes through us. Their privacy policy and your account settings apply. Skip AI and nothing goes there.

## What goes to other services

Your Mac contacts each service directly, only for the job listed below. Like any website, it sees your internet address.

| Service | What it receives | When |
|---|---|---|
| anilist.co, tvmaze.com, en.wikipedia.org | Words you search for | You search for movies or shows, or open Search |
| anilist.co, tvmaze.com, wikimedia.org | Which cover to fetch | A cover is shown for the first time |
| archive.org | Words you search for, and the film you play | You browse or play from the Internet Archive |
| itunes.apple.com, mzstatic.com (Apple) | Which TV app icons to fetch | You open Apps the first time |
| plex.tv | Your sign-in | You connect Plex |
| Your Jellyfin or Plex server | What you play and your playback spot | You connect a server |
| The websites you add or play from | The same data as watching there in a browser | You play a video from them |
| Tailscale | Encrypted traffic over your own Tailscale account | You turn on Away From Home |
| huggingface.co | A download request for the speech model | You first use captions or ask what was said |
| couchpilot.smartfront.ai (hosted by Vercel) | A request for the page or the download | You visit our page or install from it |
| astral.sh, ffmpeg.martin-riedl.de, claude.ai, chatgpt.com, antigravity.google | A download request for a needed tool | You install CouchPilot or connect an AI |

YouTube, Netflix and other apps on your TV follow their own privacy policies.

## Signing in to websites

When you sign in to a website you added, you type your password into the site's own page, in a window on your Mac. CouchPilot doesn't see or store the password. Like any browser, it keeps the site's cookies, which is how the site knows you next time. They stay on your Mac, in a folder only your account can open. They aren't encrypted by CouchPilot, so keep FileVault on. **Sign Out** beside the site deletes them, and so does removing the site. Spudnik's AI never gets them. If you choose **Use Chrome Sign-In**, the extension copies that one site's cookies and saved data from Chrome to CouchPilot on the same Mac. It never copies your Google account or any other site.

## The Chrome extension

The extension is optional. It spots video streams on pages you open so you can play them with one click. That list stays in Chrome's memory until you close Chrome. When you send a video to the TV, its stream goes to CouchPilot on the same Mac. When Spudnik looks for a title, he opens only the websites you added. Nothing goes anywhere else, and we never sell, share or use any of it for ads.

## People you share with

Phones you pair can control the TV, talk to Spudnik and view your watch history. Movie Night guests can only vote and enter a name and a mood. Their moods go to the AI you chose, so Spudnik can pick for the room.

## Check it yourself

Open a network monitor such as Little Snitch to watch every connection. With nothing playing and no AI at work, CouchPilot talks only to your TV and your own devices. Our automated tests also fail if the code holds any internet address missing from this page.

## Changes and questions

If this changes, we will post it here and in the app first. Questions: open an issue on CouchPilot's GitHub page.
