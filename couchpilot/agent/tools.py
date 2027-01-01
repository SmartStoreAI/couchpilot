# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The tools Spudnik is offered, as MCP describes them. What each one does is in toolbox.py."""

from .. import doctor
from ..control import picture
from ..control.apps import APPS
from ..control.keys import FOR_SPUDNIK


def tool(name, about, required=(), /, **props):
    return {
        "name": name,
        "description": about,
        "inputSchema": {
            "type": "object",
            "properties": props,
            "required": list(required),
            "additionalProperties": False,
        },
    }


def text(d, **k):
    return {"type": "string", "description": d, **k}


def number(d):
    return {"type": "number", "description": d}


TOOLS = [
    tool(
        "status",
        (
            "What the TV is doing now, in words: what plays, where in it, the volume, and which "
            "app is in front. Changes nothing."
        ),
    ),
    tool(
        "look",
        (
            "See what is on the TV. For a video you cast it gives the exact frame, plus the "
            "subtitle lines just before it; for any other app, a picture of the TV's screen. Give "
            "`at` to see another moment, or `spread` for several frames leading up to it, to "
            "follow a scene."
        ),
        at=number("Seconds into the video. Leave out for now."),
        spread=number(
            "Also show frames from this many seconds before, evenly spaced (four pictures in all)"
        ),
    ),
    tool(
        "listen",
        (
            "Write down what was said in a stretch of the video, with times, in its original "
            "language, by listening to it. Use it when there are no subtitle lines, to check a "
            "translation, to recap an episode, or to find the scene someone describes and then "
            "`control` seek to it. A minute takes about 10 seconds; a whole episode takes about "
            "two minutes the first time, and nothing after that."
        ),
        seconds=number(
            "How far back to listen, 5 to 3600. Default 60. For a recap, the current "
            "position; to find a scene, the whole length with `at` set to the end."
        ),
        at=number("Seconds into the video where the stretch ends. Leave out for now."),
    ),
    tool(
        "control",
        "Run the player: pause, resume, stop, next (episode), seek, volume or subs.",
        ["action"],
        action=text(
            "What to do", enum=["pause", "resume", "stop", "next", "seek", "volume", "subs"]
        ),
        value=text(
            "seek: 5:00, +30 or -30. volume: 0 to 100. subs: on, off, or a language such as Spanish."
        ),
    ),
    tool(
        "find",
        (
            "Look for a film or show by name everywhere they can play it for nothing: their own libraries (Jellyfin, "
            "Plex), the Internet Archive, the files on the Mac, and ALL of their saved websites at once, however many. "
            "Always the first step. It names the sites that have it, and those that could not be searched."
        ),
        ["words"],
        words=text("Part of the title, such as `alien`"),
    ),
    tool(
        "library",
        "Search the video files on the Mac.",
        match=text("Words in the file name; leave out for the newest"),
    ),
    tool(
        "browse",
        (
            "Read a page on one of the saved sites, signed in as its owner: its text and its "
            "links. Use a site's search address to search it. For the rest of the web use "
            "WebSearch."
        ),
        ["url"],
        url=text("Full address on a saved site"),
    ),
    tool(
        "site_note",
        (
            "Keep one line about how a saved site works, such as its search address, so next time "
            "is faster."
        ),
        ["site", "note"],
        site=text("The site's host"),
        note=text("At most 300 characters"),
    ),
    tool(
        "play",
        (
            "Start something on the TV, replacing what is on: a video file from `library`, or the "
            "page of an episode or film on a saved site. The next episode follows on its own. "
            "Only when the person asked to watch it."
        ),
        ["title"],
        title=text("Name to show, with the episode"),
        url=text(
            "The page that holds the player, on a saved site, or the name `find` gave, such "
            "as jellyfin:1a2b:9f3c"
        ),
        file=text("The file's path, exactly as `library` gives it"),
        at=number("Start at this many seconds"),
        choose={
            "type": "array",
            "items": {"type": "string"},
            "maxItems": 4,
            "description": (
                "What to press on the page first, in order, by its words: a cover over the "
                "player, a server, a language. Only if a first try failed and listed them."
            ),
        },
    ),
    tool(
        "open_app",
        (
            "Open one of the TV's own apps, or search everything on it with app `search`. For "
            "youtube give `url` the exact video address and it starts playing at once. For "
            "netflix a title address opens its page. A query searches youtube, netflix or "
            "everything; the other apps just open."
        ),
        ["app"],
        app=text("Which app", enum=[*APPS, "search", "settings"]),
        query=text("What to look for"),
        url=text("A title or video address of that service"),
    ),
    tool(
        "press",
        (
            "Press keys on the TV's remote, to move around in one of its apps. Look afterwards. "
            "Never confirm a purchase, a subscription or a change of settings."
        ),
        ["keys"],
        keys={
            "type": "array",
            "items": {"type": "string", "enum": list(FOR_SPUDNIK)},
            "maxItems": 12,
        },
    ),
    tool(
        "picture",
        (
            "Read or change the TV's picture. With nothing given it only reads. Give every change "
            "at once: the person sees the list on their phone and says yes one time, and then all "
            "of it is done. `undo` puts the last change back. Films in a dark room: mode "
            "filmmaker, smoothing off. Films in a bright room: mode movie, brightness 70 or more, "
            "smoothing off. Sport: mode sports, smoothing medium. Back to automatic: mode "
            "intelligent. The soap opera look is smoothing. Ordinary and HDR video keep separate "
            "settings, and only the kind that is on now changes: say so if it matters."
        ),
        [],
        mode=text("Picture mode", enum=list(picture.MODES)),
        brightness=number("0 to 100"),
        smoothing=text("Motion smoothing", enum=list(picture.LEVELS["smoothing"])),
        warmth=text("Color warmth", enum=list(picture.LEVELS["warmth"])),
        undo={"type": "boolean"},
    ),
    tool(
        "suggest",
        (
            "Show up to six things to watch as cards the person can tap. Use it whenever you "
            "recommend something, instead of a list in your words. Put `url` or `file` only if "
            "you found that exact page or file; otherwise name the app, and a tap searches there."
        ),
        ["items"],
        items={
            "type": "array",
            "maxItems": 6,
            "items": {
                "type": "object",
                "required": ["title", "why"],
                "properties": {
                    "title": text("Name"),
                    "why": text("One short line on why it fits this person"),
                    "about": text("Year, length, kind"),
                    "where": text("Site or service"),
                    "url": text("Its page on a saved site"),
                    "ready": {
                        "type": "boolean",
                        "description": (
                            "true if `url` is the very page with the player: a film, or one episode"
                        ),
                    },
                    "file": text("Its path on the Mac"),
                    "app": text("The service it is on, if not a saved site", enum=[*APPS]),
                    "video": text(
                        "youtube only: the exact address of the video, so a tap plays it at "
                        "once. Search for it first."
                    ),
                },
            },
        },
    ),
    tool(
        "lineup",
        (
            "Their playlist: things that play one after another. Without `add` it makes a new one of two or more and "
            "starts it: for a mood, a length of time or a whole evening. With `add` it puts them in the playlist they "
            'have, `next` or at the `end`, and leaves what is on alone: for "add", "queue" or "play after '
            'this". Check that every item exists first.'
        ),
        ["name", "items"],
        name=text("What to call it"),
        add=text("Leave out to start a new playlist", enum=["next", "end"]),
        items={
            "type": "array",
            "minItems": 1,
            "maxItems": 60,
            "items": {
                "type": "object",
                "required": ["title"],
                "properties": {
                    "title": text("Name"),
                    "about": text("Length, or a word on it"),
                    "video": text("Exact YouTube address"),
                    "url": text("The very page with the player, on a saved site"),
                    "file": text("Path from `library`"),
                },
            },
        },
    ),
    tool(
        "mission",
        (
            "Start or stop one of your missions. captions: live captions on the phone, in "
            "`language`, for a video sent from the app. gallery: you heckle along. night: a "
            "volume ceiling between two hours. party: Movie Night, where guests vote."
        ),
        ["name", "on"],
        name=text("Which", enum=["captions", "gallery", "night", "party"]),
        on={"type": "boolean"},
        language=text("captions only"),
        ceiling=number("night only: 1 to 60"),
        start=number("night only: hour it starts, 0 to 23"),
        end=number("night only: hour it ends"),
    ),
    tool(
        "propose_site",
        (
            "Ask the person to add a site that is not saved yet. It waits for their Yes on the phone; after it the "
            "site can be used at once, so go on with what they asked."
        ),
        ["url"],
        url=text("Its address"),
    ),
    tool(
        "mirror",
        (
            "Show the Mac's whole screen on the TV, by the Mac's own Screen Mirroring: for a site whose video plays "
            "only in its own player. Give `url` to open that page in their browser first; they press play there. "
            "They are asked for a yes, since the TV then shows everything on that screen."
        ),
        ["on"],
        on={"type": "boolean"},
        url=text("The page to open on the Mac first, on a saved site"),
    ),
    tool("history", "What was watched lately, newest first."),
    tool(
        "remember",
        (
            "Keep one lasting thing the person told you about their taste or household, such as a "
            "show they dropped or a language they prefer."
        ),
        ["note"],
        note=text("One short line"),
    ),
    tool(
        "checkup",
        (
            "Find out why something does not work: checks the TV, its player and memory, the "
            "video's site, Chrome, the Mac and the network, and gives the log of what happened to "
            "playback lately. Changes nothing."
        ),
    ),
    tool(
        "repair",
        "Put something right. " + "; ".join(f"{k}: {v}" for k, v in doctor.REPAIRS.items()) + ".",
        ["what"],
        what=text("Which", enum=list(doctor.REPAIRS)),
    ),
    tool(
        "report",
        (
            "Leave a note for the person who maintains this app, with the measurements attached. "
            "For a fault in the app itself, or when they ask you to tell its maker."
        ),
        ["problem"],
        problem=text("What went wrong and what you found, in a few plain sentences"),
    ),
    tool(
        "sleep_timer",
        "Pause the TV after some minutes. 0 cancels.",
        ["minutes"],
        minutes=number("0 to 600"),
    ),
]
