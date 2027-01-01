# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""The subtitles a website has for a video, apart from its picture: fetched, cleaned, named, and the right one first.

They are strangers' files. So only their times and words are taken, and written down anew."""

import hashlib
import re
import subprocess
import time
import urllib.error
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path
from urllib.parse import unquote, urljoin, urlsplit

from .. import net, settings, store
from .probe import tool

# What was found: url, and where known label, lang, shown (the page has it on), text, frame (who asked for it), and
# playlist for one that comes in pieces. What comes of it: {label, lang, file}, the one to show first.
Found = dict
Track = dict

MOST, BIG = 30, 5_000_000  # tracks of a video, and bytes of one
PATIENCE = 10  # seconds for all of them
KEPT = 2 * 86400  # seconds: an episode can be made ready long before it is watched
NAMES = {
    "English": "en eng",
    "Vietnamese": "vi vie tiếng việt vietsub",
    "Spanish": "es spa español espanol castellano",
    "Portuguese": "pt por português portugues",
    "French": "fr fre fra français francais",
    "German": "de ger deu deutsch",
    "Italian": "it ita italiano",
    "Russian": "ru rus русский",
    "Japanese": "ja jp jpn 日本語",
    "Korean": "ko kor 한국어",
    "Chinese": "zh chi zho cn 中文 简体中文 繁體中文 chs cht",
    "Arabic": "ar ara العربية",
    "Hindi": "hi hin हिन्दी",
    "Indonesian": "id ind indo bahasa",
    "Malay": "ms may msa melayu",
    "Thai": "th tha ไทย",
    "Filipino": "fil tl tgl tagalog",
    "Turkish": "tr tur türkçe turkce",
    "Polish": "pl pol polski",
    "Dutch": "nl dut nld nederlands",
    "Swedish": "sv swe svenska",
    "Norwegian": "no nor nb nob norsk",
    "Danish": "da dan dansk",
    "Finnish": "fi fin suomi",
    "Czech": "cs cze ces čeština",
    "Slovak": "sk slo slk slovenčina",
    "Hungarian": "hu hun magyar",
    "Romanian": "ro rum ron română",
    "Bulgarian": "bg bul български",
    "Greek": "el gre ell ελληνικά",
    "Hebrew": "he heb iw עברית",
    "Ukrainian": "uk ukr українська",
    "Persian": "fa per fas فارسی",
    "Bengali": "bn ben বাংলা",
    "Tamil": "ta tam தமிழ்",
    "Telugu": "te tel తెలుగు",
    "Croatian": "hr hrv hrvatski",
    "Serbian": "sr srp српски",
}
CODES = {word: name for name, words in NAMES.items() for word in [name.lower(), *words.split()]}
TIME = r"(?:(\d+):)?(\d{1,2}):(\d{2})[.,](\d{1,3})"
CUE = re.compile(rf"{TIME}[ \t]*-->[ \t]*{TIME}([^\n]*)\n(.*?)(?=\n[ \t]*\n|\Z)", re.S)
PLACE = re.compile(r"\b(?:line|position|align|size):[\w%.,-]+")
TAGS = re.compile(r"<(?!/?[ibu]>)[^>]*>|\{\\[^}]*\}")
PICTURES = re.compile(
    r"#xywh=|\.(?:jpe?g|png|webp|gif)\b", re.I
)  # the small pictures of a player's time line
PARTIAL = re.compile(r"\b(signs?|songs?|forced|commentary)\b", re.I)


def code_of(name: str | None) -> str:
    """As a TV wants it. It has to be told something."""
    return NAMES[name].split()[0] if name in NAMES else "und"


def language(lang: str | None, label: str | None, url: str = "") -> str | None:
    """Its name in English, by what the page says of it, or else by the file's name, such as eng-2.vtt."""
    for said in (lang, label):
        words = re.split(r"[\W\d_]+", (said or "").lower())
        if name := next((CODES[w] for w in words if w in CODES), None):
            return name
    stem = Path(unquote(urlsplit(url).path)).stem.lower()
    words = [w for w in re.split(r"[\W\d_]+", stem) if w]
    # Two letters in the middle of a name are more often a word of a title.
    sure = [w for n, w in enumerate(words) if len(w) > 2 or n == len(words) - 1]
    return next((CODES[w] for w in reversed(sure) if w in CODES), None)


def clean(text: str) -> list[str]:
    """Each line with its time, as WebVTT has it. Nothing for a file that is not subtitles."""
    if "[Events]" in text[:200_000]:  # .ass
        read = [tool("ffmpeg"), "-v", "error", "-f", "ass", "-i", "pipe:0", "-f", "webvtt", "-"]
        r = subprocess.run(read, input=text.encode(), capture_output=True, timeout=30, check=False)
        text = r.stdout.decode("utf-8", "replace")
    cues, pictures = [], 0
    for m in CUE.finditer(text.replace("\r\n", "\n").replace("\r", "\n") + "\n\n"):
        h, mi, s, ms, h2, mi2, s2, ms2, how, words = m.groups()
        words = TAGS.sub("", words).replace("-->", "→").strip()
        pictures += bool(PICTURES.search(words))
        if words:
            begins = f"{int(h or 0):02}:{int(mi):02}:{s}.{ms:0<3}"
            ends = f"{int(h2 or 0):02}:{int(mi2):02}:{s2}.{ms2:0<3}"
            placed = "".join(f" {p}" for p in PLACE.findall(how))
            cues.append(f"{begins} --> {ends}{placed}\n{words}\n")
    return [] if pictures * 2 > len(cues) else list(dict.fromkeys(cues))


def in_playlist(text: str, at: str) -> list[Found]:
    """The subtitles a stream's own playlist names."""
    found = []
    for line in re.findall(r"^#EXT-X-MEDIA:(.*TYPE=SUBTITLES.*)$", text, re.M):
        said = {k: q or v for k, q, v in re.findall(r'([A-Z-]+)=(?:"([^"]*)"|([^,\s]*))', line)}
        if said.get("URI"):
            label = said.get("NAME", "") + (" forced" if said.get("FORCED") == "YES" else "")
            about = {"label": label, "lang": said.get("LANGUAGE"), "playlist": True}
            shown = said.get("DEFAULT") == "YES"
            found.append({"url": urljoin(at, said["URI"]), "shown": shown, **about})
    return found


def read(url: str, headers: dict, origin: str | None) -> str:
    with net.fetch(url, headers, origin, timeout=6) as r:
        return r.read(BIG).decode("utf-8-sig", "replace")


def fetched(one: Found, headers: dict, until: float) -> list[str]:
    """Its lines. What the page could read itself it has given already."""
    if one.get("text"):
        return clean(one["text"])
    if frame := one.get("frame"):
        u = urlsplit(frame)
        headers = {"Referer": f"{u.scheme}://{u.netloc}/", "Origin": f"{u.scheme}://{u.netloc}"}
    origin = urlsplit(one["url"]).hostname
    try:
        text = read(one["url"], headers, None if one.get("frame") else origin)
        if not one.get("playlist"):
            return clean(text)
        pieces = [urljoin(one["url"], line) for line in re.findall(r"^(?!#)\S+", text, re.M)]
        pool = ThreadPoolExecutor(8)
        work = [pool.submit(read, piece, headers, origin) for piece in dict.fromkeys(pieces)]
        try:
            # ponytail: times as written; a stream whose pieces count from elsewhere (X-TIMESTAMP-MAP) would be off
            texts = [w.result(max(0.1, until - time.time())) for w in work]
        finally:
            pool.shutdown(wait=False, cancel_futures=True)
        return list(dict.fromkeys(cue for text in texts for cue in clean(text)))
    except (OSError, urllib.error.URLError, ValueError, TimeoutError):
        return []


@lru_cache(1)
def of_this_mac() -> list[str]:
    """The languages its owner reads, the first one first."""
    ask = ["/usr/bin/defaults", "read", "-g", "AppleLanguages"]
    said = subprocess.run(ask, capture_output=True, text=True, check=False).stdout
    codes = re.findall(r"\b([a-z]{2,3})\b(?:-|\")", said)
    return [CODES[c] for c in codes if c in CODES]


def rank(one: Found, name: str | None) -> tuple:
    """What they chose last; what the page shows; what they read; English; and a whole track before its signs only."""
    mine = of_this_mac()
    return (
        bool(PARTIAL.search(one.get("label") or "")),
        name is None or name != store.read("words.json", {}).get("lang"),
        not one.get("shown"),
        mine.index(name) if name in mine else len(mine),
        name != "English",
    )


def ready(found: list[Found], headers: dict | None = None) -> list[Track]:
    """Kept as files, since the keeper that serves them may be started again without the page."""
    found = [f for f in found if isinstance(f.get("url"), str)][:MOST]
    named = [(one, language(one.get("lang"), one.get("label"), one["url"])) for one in found]
    named.sort(key=lambda n: rank(*n))
    until = time.time() + PATIENCE
    pool = ThreadPoolExecutor(6)
    work = [(one, name, pool.submit(fetched, one, headers or {}, until)) for one, name in named]
    folder = settings.state_dir() / "words"
    folder.mkdir(mode=0o700, exist_ok=True)
    for old in folder.glob("*.vtt"):
        if time.time() - old.stat().st_mtime > KEPT:
            old.unlink(missing_ok=True)
    tracks: list[Track] = []
    for one, name, lines in work:
        try:
            cues = lines.result(max(0.1, until - time.time()))
        except TimeoutError:
            continue
        text = "WEBVTT\n\n" + "\n".join(cues)
        file = str(folder / f"{hashlib.sha256(text.encode()).hexdigest()[:16]}.vtt")
        if not cues or any(t["file"] == file for t in tracks):
            continue
        Path(file).write_text(text)
        label = name or " ".join(re.sub(r"[<>\"\n]", " ", one.get("label") or "").split())[:40]
        label = label or "Subtitles"
        if PARTIAL.search(one.get("label") or ""):
            label += " (signs)"
        same = sum(
            re.fullmatch(rf"{re.escape(label)}(?: \d+)?", t["label"]) is not None for t in tracks
        )
        tracks.append(
            {"label": f"{label} {same + 1}" if same else label, "lang": name, "file": file}
        )
    pool.shutdown(wait=False, cancel_futures=True)
    return tracks
