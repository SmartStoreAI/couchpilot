# Copyright 2026 Kanata Juichiro | SmartFront AI. Free for personal use, not for sale: see LICENSE.md and COMMERCIAL.md.
# SPDX-License-Identifier: LicenseRef-PolyForm-Strict-1.0.0
"""One title, looked for on every saved website at once.

How a site is searched is found out by itself, once: by the address its search form leads to, or else by typing into its
search box. It counts as known only when a title that is on the site has been found that way, and is not shown for a
word that means nothing. So "not there" is never said of a site whose search did not work. Sites that answer a plain
request are asked by one, which takes a moment; only the others need a page of the browser. So a hundred sites take
little longer than five.
"""

import re
import threading
import time
from collections.abc import Iterable
from concurrent.futures import Future, ThreadPoolExecutor, wait
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from html.parser import HTMLParser
from typing import Any
from urllib.parse import quote, unquote, urljoin, urlsplit

from .. import net, store
from ..catalogue import titles
from ..catalogue.titles import bare
from ..refusals import Refusal
from ..words import complain
from . import hands
from .bridge import Bridge
from .hands import Tab
from .sites import FILE, sites

AT_ONCE, PAGES = (
    64,
    4,
)  # sites asked at the same time, and how many of them by a page of the browser
PATIENCE = 22  # seconds; slower sites go on, and their answer is there for the next question
FRESH = 900  # seconds an answer is good for
RETRY = 8  # and one that was none
OUTDATED = 5  # seconds after which a question that waits gives way to a newer one
AGAIN = 2 * 3600  # seconds before a site whose search was not found out is tried again
A_WEEK = 7 * 86400  # and before one that works is looked at again
TRIES = 5  # titles a way of searching gets to show that it works
NONSENSE = ("zqxjvw", "wkpfqz")  # on no site; what is shown for these is shown for everything
PER_SITE = 5
OFFERED, IN_ALL = 3, 15  # under other names: of one site, and altogether
SETTLES, SLOW = (
    7,
    4,
)  # seconds a page gets to show what it found, and at least gets before that is nothing
PAGE_LIMIT = 3_000_000
AGENT = "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) CouchPilot/1.0"
HERE = "{words}"  # where the words go in a search address
NAMED = re.compile(
    r"^(q|s|k|kw|key|word|words|keyword|keywords|query|search|tu-?kh\w+|term|text|name|title)$",
    re.I,
)
NOT_A_TITLE = re.compile(
    r"/(genre|genres|the-loai|tag|tags|category|country|quoc-gia|year|studio|login|register|user)s?/",
    re.I,
)

EPISODE = re.compile(
    r"(tap|ep|episode|chap|xem-phim|watch)?([-_]?\d+)*(\.\w{2,5})?", re.I
)  # all of a part of an address
LOOKING = re.compile(r"/(search|tim-kiem|find|browse)\b", re.I)

ELSEWHERE = re.compile(
    r"/(log-?in|sign-?in|dang-?nhap|account|auth|verify|xac-minh|captcha|blocked|error|404|maintenance)",
    re.I,
)
PART = "\u2502"  # between the parts of what a card says (cards in extension/hands.js)

Links = list[tuple[str, str]]  # name, address


@dataclass
class Answer:
    """What one site said. `maybe`: what its own search offers under other names, for somebody who can read them to
    judge. `why`: it could not be searched, and the reason."""

    host: str
    hits: Links = field(default_factory=list)
    maybe: Links = field(default_factory=list)
    why: str = ""


class Finder:
    def __init__(self, bridge: Bridge):
        self.bridge = bridge
        self.pool = ThreadPoolExecutor(AT_ONCE, thread_name_prefix="find")
        # Those that need the browser queue by themselves, so that they never hold up the others.
        self.slow_pool = ThreadPoolExecutor(PAGES, thread_name_prefix="find-page")
        self.pages = threading.Semaphore(PAGES)
        self.lock = threading.Lock()
        self.under_way: dict[tuple[str, str], tuple[float, Future]] = {}
        self.led_to: dict[str, str] = {}  # where a site's search box led last
        self.passed_by: dict[str, float] = {}
        self.learning: dict[str, threading.Lock] = {}
        self.always: dict[
            str, set[str] | None
        ] = {}  # what a site shows whatever one looks for; None: that changes

    def look(
        self, names: Iterable[str], patience: float = PATIENCE
    ) -> tuple[list[Answer], list[str]]:
        """Every site's answer, and the hosts that have not answered yet. `names`: the title, and what else it is
        called."""
        wanted = [n for n in dict.fromkeys(bare(n) for n in names) if n][:4]
        if not wanted:
            return [], []
        asked = {self.ask(s, wanted): s["host"] for s in sites()}
        done, _ = wait(asked, timeout=patience)
        answers = [f.result() for f in asked if f in done and not f.cancelled()]
        return answers, [host for f, host in asked.items() if f not in done or f.cancelled()]

    def ask(self, site: dict, wanted: list[str]) -> Future:
        key, now = (site["host"], wanted[0]), time.time()
        with self.lock:
            for old, (since, job) in list(self.under_way.items()):
                if job.done() and now - since > FRESH:
                    self.under_way.pop(old)
                elif old[1] != key[1] and now - since > OUTDATED and job.cancel():
                    self.under_way.pop(
                        old
                    )  # had not begun, and somebody has asked for something else since
            known = self.under_way.get(key)
            # What could not be searched may be possible now: a check has been passed, or a sign-in made.
            stale = known and known[1].done() and (known[1].cancelled() or known[1].result().why)
            if not known or (stale and now - known[0] > RETRY):
                quick = (site.get("search") or {}).get("plain")
                pool = self.pool if quick else self.slow_pool
                known = self.under_way[key] = (now, pool.submit(self.one, site, wanted))
            return known[1]

    def one(self, site: dict, wanted: list[str]) -> Answer:
        answer = Answer(site["host"])
        try:
            how = self.known(site, wanted[0])
            for name in wanted:
                found = self.search(site, how, name)
                answer.hits = fitting(found, name, site["host"])
                if answer.hits:
                    break
                answer.maybe = answer.maybe or self.offered(site, how, found)
        except Refusal as r:
            answer.why = "it wants to see a person first" if r.code == "human_check" else r.message
        except Exception as e:
            complain("find", f"{site['host']}: {type(e).__name__}: {e}")
            answer.why = "it did not answer"
        return answer

    def offered(self, site: dict, how: dict, found: Links) -> Links:
        """What a site's search gives for these words and not for just any: often the same title in the site's own
        language."""
        host = site["host"]
        if host not in self.always:
            self.always[host] = self.shown_to_all(site, how)[1]
        always = self.always[host]
        if always is None:
            return []
        own = {url: said for said, url in found if url not in always and is_title(url, host)}
        return [(named(said), url) for url, said in own.items()][:OFFERED]

    # --- how a site is searched ---
    def known(self, site: dict, name: str | None = None) -> dict:
        """{url, plain} or {box}. Found out now if it is not known yet; `name`: what is being looked for."""
        how = site.get("search") or {}
        if how.get("url") or how.get("box"):
            return how
        if time.time() - how.get("tried", 0) < AGAIN:
            raise Refusal("not_found", how.get("why") or "its search was not found")
        return self.learn(site, name)

    def learn(self, site: dict, name: str | None = None) -> dict:
        """One at a time for each site: a question and the look ahead may want to know the same."""
        host, found_out = site["host"], (site.get("search") or {}).get("at", 0)
        with self.lock:
            learning = self.learning.setdefault(host, threading.Lock())
        with learning:
            now = next((s.get("search") or {} for s in sites() if s["host"] == host), {})
            if now.get("at", 0) > found_out:
                return now  # somebody else has, meanwhile
            try:
                how = {**self.find_out(site, name), "at": int(time.time())}
            except Refusal as r:
                # A way that has worked is kept, and what passes by itself is not held against a site.
                if not now.get("at") and r.code not in (
                    "human_check",
                    "signed_out",
                    "browser_away",
                ):
                    keep(host, {"tried": time.time(), "why": r.message})
                raise
            keep(host, how)
            return how

    def learn_ahead(self) -> None:
        """For as long as the service runs: finds out about new sites, and looks now and then whether an old way still
        works, so that a question does not have to wait for it."""
        while True:
            time.sleep(30)
            for site in sites():
                how = site.get("search") or {}
                since = max(
                    how.get("at", 0), how.get("tried", 0), self.passed_by.get(site["host"], 0)
                )
                rest = A_WEEK if how.get("at") else AGAIN
                if how.get("at") and site["host"] not in self.always and self.bridge.answers(60):
                    self.get_ready(site, how)
                if time.time() - since < rest or not self.bridge.answers(60):
                    continue
                self.passed_by[site["host"]] = time.time()
                try:
                    self.learn(site)
                except Refusal:
                    pass
                except Exception as e:
                    complain("find", f"{site['host']}: {type(e).__name__}: {e}")

    def get_ready(self, site: dict, how: dict) -> None:
        """What a known site shows for nonsense, asked before anybody waits for it."""
        try:
            self.always[site["host"]] = self.shown_to_all(site, how)[1]
        except (Refusal, OSError, ValueError):
            self.always[site["host"]] = None  # then nothing of it is offered as a maybe

    def find_out(self, site: dict, name: str | None) -> dict:
        ways: list[dict] = []
        if page := plain(site["url"]):
            ways = [{"url": u, "plain": True} for u in dict.fromkeys(page.searches)]
            if proven := self.first_that_works(site, ways, page.links, name):
                return proven
        with self.pages:
            links, found = hands.in_tab(self.bridge, site["url"], front_page)
        ways = [
            {"url": u, "plain": False} for u in dict.fromkeys([*(w["url"] for w in ways), *found])
        ]
        if proven := self.first_that_works(site, [*ways, {"box": True}], links, name):
            return proven
        raise Refusal("not_found", "its search was not found")

    def first_that_works(
        self, site: dict, ways: list[dict], front: Links, name: str | None
    ) -> dict | None:
        """The first way that finds something which is there, and does not show it to everybody anyway."""
        there, host = [*([name] if name else []), *samples(front, site["host"])], site["host"]
        for way in ways:
            try:
                always, known = self.shown_to_all(site, way)
            except (Refusal, OSError, ValueError):
                continue
            telling = [t for t in there if not fitting(always, t, host)]
            for sample in telling[:TRIES]:
                try:
                    found = self.search(site, way, sample, proving=True)
                except (Refusal, OSError, ValueError):
                    break
                # The title itself; or, where nonsense brings nothing, something: it may go by another name there.
                own = known is not None and self.is_its_own(site, way, found, known)
                if own or fitting(found, sample, host):
                    self.always[host] = known
                    return self.shorter(site, way, sample) if way.get("box") else way
        return None

    def is_its_own(self, site: dict, way: dict, found: Links, known: set[str]) -> bool:
        """Are there titles for these words that nonsense does not bring, also not when it is asked once more?"""
        new = {u for _, u in found if u not in known and is_title(u, site["host"])}
        if not new:
            return False
        try:
            return not new & {u for _, u in self.search(site, way, NONSENSE[0], proving=True)}
        except (Refusal, OSError, ValueError):
            return False

    def shown_to_all(self, site: dict, way: dict) -> tuple[Links, set[str] | None]:
        """What the site shows for words that mean nothing. The addresses are None when that is something else every
        time: then nothing can be told from it."""
        first, second = (self.search(site, way, words, proving=True) for words in NONSENSE)
        one, two = {u for _, u in first}, {u for _, u in second}
        return [*first, *second], (one | two if one == two else None)

    def shorter(self, site: dict, way: dict, name: str) -> dict:
        """Typing into the box often leads to an address with the words in it, which is quicker next time."""
        try:
            self.search(site, way, name, press=True)
        except Refusal:
            return way
        for said in {quote(name), name.replace(" ", "+"), name.replace(" ", "-")}:
            if said in self.led_to.get(site["host"], ""):
                by_address = {"url": self.led_to[site["host"]].replace(said, HERE), "plain": False}
                try:
                    if fitting(self.search(site, by_address, name), name, site["host"]):
                        return by_address
                except Refusal:
                    pass
        return way

    def search(
        self, site: dict, how: dict, name: str, press: bool = False, proving: bool = False
    ) -> Links:
        """`proving`: only what the search itself has brought, and not what the page showed before."""
        host = site["host"]
        if how.get("box"):
            with self.pages:
                new, before, self.led_to[host] = hands.in_tab(
                    self.bridge, site["url"], lambda tab: typed(tab, name, host, press)
                )
            featured = {url for _, url in fitting(before, name, host)} if not proving else set()
            return [*new, *(x for x in before if x[1] in featured)]
        url = how["url"].replace(HERE, quote(name))
        if how.get("plain") and (page := plain(url, least=1)) and same_place(page.url, url):
            return page.links
        with self.pages:
            return hands.in_tab(self.bridge, url, lambda tab: settled(tab, name, host))


def same_place(there: str, asked: str) -> bool:
    """Not led to the front page, a sign-in or a notice, where finding nothing would mean nothing. Another address for
    the same search is fine."""
    path = unquote(urlsplit(there).path).rstrip("/")
    return path == unquote(urlsplit(asked).path).rstrip("/") or bool(
        path and not ELSEWHERE.search(path)
    )


def keep(host: str, how: dict) -> None:
    store.update(
        FILE, [], lambda every: [{**s, "search": how} if s["host"] == host else s for s in every]
    )


# ---------- in a page of the browser ----------


def front_page(tab: Tab) -> tuple[Links, list[str]]:
    links = settled(tab, None, "")
    return links, [u for u in tab.first("searches") or [] if HERE in u]


def typed(tab: Tab, name: str, host: str, press: bool = False) -> tuple[Links, Links, str]:
    """Types into the page's search box, as a person would: what that brought, what was there, and where it led."""
    settled(tab, None, host)
    before = links_of(tab)
    had = {url for _, url in before}
    for last in (False, False, False, True):  # a button may have to bring the box out first
        if tab.first("seek", name, last):
            break
        time.sleep(0.4)
    else:
        raise Refusal("not_found", "its search box was not found")
    links = settled(tab, name, host, had, seconds=2)  # many show it while one types
    if press or not fitting(links, name, host):
        tab.run("enter", name)
        time.sleep(1.2 if press else 0)  # the address can change a moment after
        links = settled(tab, name, host, had) or links
    return links, before, str((tab.first("read", "") or {}).get("url", ""))


def settled(
    tab: Tab, name: str | None, host: str, before: Iterable[str] = (), seconds: float = SETTLES
) -> Links:
    """The page's links, once there is what was looked for, or no more are coming."""
    begun, last, same = time.time(), -1, 0
    links: Links = []
    while time.time() - begun < seconds:
        time.sleep(0.35)
        links = [x for x in links_of(tab) if x[1] not in before]
        if name and fitting(links, name, host):
            return links
        same = same + 1 if len(links) == last else 0
        last = len(links)
        # A page that has brought nothing yet may still be asking its server.
        if (
            same >= (6 if name else 3)
            and (links or name)
            and (not name or time.time() - begun > SLOW)
        ):
            break
    tab.signed_in()  # a wall in the place of the page: then it is asked in the browser where they are signed in
    return links


def links_of(tab: Tab) -> Links:
    return [(name, url) for name, url in tab.first("cards") or []]


# ---------- by a plain request ----------


class Page(HTMLParser):
    """The links of a page, with their names, and the addresses its search forms lead to."""

    def __init__(self, url: str, text: str):
        super().__init__(convert_charrefs=True)
        self.url, self.links, self.searches = url, [], []  # type: str, Links, list[str]
        self.form: dict[str, Any] | None = None
        self.link: list[str] | None = None
        self.to = ""
        for told in re.findall(
            r'"(?:urlTemplate|target)"\s*:\s*"(https?:[^"]+\{[^"}]+\}[^"]*)"', text
        ):
            self.searches.append(re.sub(r"\{[^}]+\}", HERE, told.replace("\\/", "/"), count=1))
        self.feed(text)

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        a = {k: v or "" for k, v in attrs}
        if tag == "a" and a.get("href"):
            self.close_link()
            self.link, self.to = (
                [a.get("title") or a.get("aria-label") or ""],
                urljoin(self.url, a["href"]),
            )
        elif tag == "img" and self.link is not None:
            self.link.append(a.get("alt", ""))
        elif tag == "form":
            asks = a.get("method", "get").lower() == "get"
            self.form = (
                {"to": urljoin(self.url, a.get("action") or self.url), "more": []} if asks else None
            )
        elif tag == "input" and self.form is not None and a.get("name"):
            if a.get("type", "text").lower() in ("search", "text") and (
                a.get("type") == "search" or NAMED.match(a["name"])
            ):
                self.form["words"] = a["name"]
            elif a.get("type") == "hidden":
                self.form["more"].append(f"{quote(a['name'])}={quote(a.get('value', ''))}")

    def handle_data(self, data: str) -> None:
        if self.link is not None:
            self.link.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == "a":
            self.close_link()
        elif tag == "form" and self.form:
            if words := self.form.get("words"):
                to = self.form["to"].split("#")[0].split("?")[0]
                self.searches.append(
                    f"{to}?{'&'.join([f'{quote(words)}={HERE}', *self.form['more']])}"
                )
            self.form = None

    def close_link(self) -> None:
        if self.link is None:
            return
        # What the link says; and where that is nothing, its title or its picture's.
        said = [" ".join(part.split()) for part in self.link]
        name = " ".join(dict.fromkeys(p for p in said if p))
        if name and self.to.startswith("http"):
            self.links.append((name[:160], self.to.split("#")[0]))
        self.link = None


def plain(url: str, least: int = 6) -> Page | None:
    """The page by an ordinary request. None when the site does not answer those, or makes its pages by script."""
    end = time.time() + 10  # for all of it: some sites send a little at a time, for ever
    try:
        with net.fetch(url, {"User-Agent": AGENT}, urlsplit(url).hostname, timeout=6) as r:
            if "html" not in (r.headers.get_content_type() or ""):
                return None
            body = b""
            while part := r.read1(65536):
                body += part
                if time.time() > end or len(body) > PAGE_LIMIT:
                    return None
            page = Page(
                r.geturl(), body.decode(r.headers.get_content_charset() or "utf-8", "replace")
            )
    except (OSError, ValueError, LookupError):
        return None
    return page if len(page.links) >= least else None


# ---------- is it the one? ----------


def is_title(url: str, host: str) -> bool:
    """Could this lead to a film or show of this site, and not to a menu, a search or somewhere else?"""
    u = urlsplit(url)
    path = unquote(u.path).rstrip("/")
    here = (u.hostname or "").endswith(host) and path.count("/") >= 1
    return here and not NOT_A_TITLE.search(path + "/") and not LOOKING.search(path)


def same_word(a: str, b: str) -> bool:
    """Rashomon is Rashoumon: names from other alphabets are spelled in more than one way."""
    return a == b or (min(len(a), len(b)) >= 5 and SequenceMatcher(None, a, b).ratio() >= 0.87)


def has_words(said: list[str], wanted: list[str]) -> bool:
    return all(any(same_word(w, x) for x in said) for w in wanted)


def named(said: str) -> str:
    """Without what a picture's description starts with."""
    text = " ".join(said.replace(PART, " ").split())
    return re.sub(
        r"^((poster|thumbnail|image|cover|ảnh|watch)\s+((of|anime|thumbnail)\s+)*)+",
        "",
        text,
        flags=re.I,
    )


def words_of(url: str) -> list[str]:
    """The words of the show in an address: its last part, or the one before where that is only an episode."""
    parts = [p for p in unquote(urlsplit(url).path).split("/") if p]
    while len(parts) > 1 and EPISODE.fullmatch(parts[-1]):
        parts.pop()
    last = re.sub(r"\.\w{2,5}$", "", parts[-1]) if parts else ""
    return bare(last.replace("-", " ").replace("_", " ")).split()


def fitting(links: Links, name: str, host: str) -> Links:
    """Those that are named so, the closest first: every word of the title is in the link's name or its address."""
    wanted, best = bare(name).split(), {}  # type: list[str], dict[str, tuple[int, str]]
    for said, url in links:
        if not is_title(url, host):
            continue
        in_path, whole = words_of(url), named(said)
        # What a card says comes in parts: the shortest that has the title in it is its name.
        parts = [
            p for p in (*map(named, said.split(PART)), whole) if has_words(bare(p).split(), wanted)
        ]
        if parts:
            called = min(parts, key=len)
            off = len(bare(called).split()) - len(wanted)
        elif has_words(in_path, wanted):
            off, called = len(in_path) - len(wanted) + 3, f"{' '.join(in_path).title()} ({whole})"
        else:
            continue
        if url not in best or off < best[url][0]:
            best[url] = (off, called)
    order = sorted(best.items(), key=lambda x: x[1][0])
    return [(called, url) for url, (_, called) in order[:PER_SITE]]


def samples(links: Links, host: str) -> list[str]:
    """Titles that are on the site for certain, from the links of its front page: some of each kind there is much of,
    since a menu is a kind too. Longer ones first, which are seldom a menu's."""
    kinds: dict[str, list[str]] = {}
    for said, url in links:
        u = urlsplit(url)
        parts = [p for p in u.path.split("/") if p]
        if not (u.hostname or "").endswith(host) or not parts or NOT_A_TITLE.search(u.path + "/"):
            continue
        slug = [w for w in words_of(url) if len(w) > 2 and w.isalpha()]
        spoken = [w for w in bare(said.replace(PART, " ")).split() if len(w) > 2 and w.isalpha()]
        shared = [w for w in spoken if w in slug]
        if words := (shared or slug or spoken)[:3]:
            kinds.setdefault(parts[0] if len(parts) > 1 else "", []).append(" ".join(words))
    out: list[str] = []
    for names in sorted(kinds.values(), key=len, reverse=True)[:4]:
        out += sorted(dict.fromkeys(names), key=lambda n: -len(n.split()))[:8]
    return sorted(dict.fromkeys(out), key=lambda n: -len(n.split()))


def find(finder: Finder, words: str, patience: float = PATIENCE) -> tuple[list[Answer], list[str]]:
    """By that title, and by the other names it goes by: an anime is seldom listed under the one people say."""
    return finder.look([words, *titles.other_names(words)], patience)


def in_words(answers: list[Answer], slow: list[str]) -> str:
    """For Spudnik: what was found and where, and which sites it says nothing about."""
    lines = [f"{said[:110]} | {a.host} | {url}" for a in answers for said, url in a.hits]
    unsure = sorted((a for a in answers if a.maybe and not a.hits), key=lambda a: len(a.maybe))
    maybes = [f"{said[:110]} | {a.host} | {url}" for a in unsure for said, url in a.maybe][:IN_ALL]
    if maybes:
        lines += ["Offered by a site's own search, perhaps the same under another name:", *maybes]
    silent = [a.host for a in answers if not a.hits and not a.maybe and not a.why]
    if silent:
        told = ", ".join(silent[:12]) + (
            f" and {len(silent) - 12} more" if len(silent) > 12 else ""
        )
        lines.append(f"Searched, nothing by that name: {told}.")
    whys: dict[str, list[str]] = {}
    for a in answers:
        if a.why:
            whys.setdefault(a.why, []).append(a.host)
    for why, hosts in whys.items():
        lines.append(f"NOT searched ({why}): {', '.join(hosts[:40])}.")
    if slow:
        lines.append(
            f"Still being searched: {', '.join(slow[:12])}. Ask `find` for the same again in a moment."
        )
    return "\n".join(lines)
