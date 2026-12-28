# -*- coding: utf-8 -*-
"""Posters and details of the films from TMDB, saved next to the film.

This product uses the TMDB API but is not endorsed or certified by TMDB.

The functions that use the network are run in a thread by jukebox.py.  Python 2 and 3."""
from __future__ import absolute_import
import difflib
import io
import json
import os
import re
import time
import unicodedata

try:
    from urllib.parse import quote
    from urllib.request import Request, urlopen
except ImportError:  # Python 2
    from urllib import quote
    from urllib2 import Request, urlopen

from . import _
from .movies import PY3

API = "https://api.themoviedb.org/3/"
POSTER = "https://image.tmdb.org/t/p/w500"
TIMEOUT = 10
MAX_POSTER = 8 * 1024 * 1024
# A key of your own: first line of one of these files.
KEY_FILES = (
    "/etc/enigma2/moviejukebox_tmdb.key",
    "/etc/enigma2/HeadE2/tmdb.key")
# Shared key of the Lululla plugins, used without one.
FALLBACK_KEY = "5f131735e0f3315715b3fdfb81f8ef5e"
NOT_FOUND = "/etc/enigma2/moviejukebox_notfound.json"
RETRY = 30 * 86400  # Titles TMDB does not know are asked again after a month.

# Words of a file name after which there is no title any more.
JUNK = re.compile(
    r"^(\d{3,4}[pi]|4k|uhd|hdr|blu-?ray|bd(rip|mux)?|br-?rip|dvd(rip|mux|5|9)?|web(-?(dl|rip|mux))?|hdtv(rip|mux)?|"
    r"hdrip|dl(rip|mux)|x26[45]|h26[45]|hevc|avc|xvid|divx|ac3|e?ac3|dts|aac|mp3|10bit|ita|eng|subs?|multi|remux|"
    r"extended|unrated|proper|repack|cd\d|dvd\d|s\d{1,2}(e\d{1,3})?|\d{1,2}x\d{2})$", re.IGNORECASE)
SERIES = re.compile(
    r"\b(s\d{1,2}(e\d{1,3})?|\d{1,2}x\d{2}|stagione|season)\b",
    re.IGNORECASE)
YEAR = re.compile(r"^[\(\[]?((?:19|20)\d\d)[\)\]]?$")


class SaveError(Exception):
    """The folder of the film can't be written."""


def native(text):
    """str for enigma2: UTF-8 bytes on Python 2."""
    return text if PY3 or not text else text.encode("utf-8")


def unicodeText(text):
    return text if PY3 or not isinstance(
        text, bytes) else text.decode(
        "utf-8", "ignore")


def parseName(name):
    """'Il.Faro.2019.iTA.1080p.x264' -> [(title, year), ...] in the order to try."""
    text = unicodeText(name)
    text = re.sub(r"[._]+", " ", text)
    series = SERIES.search(text) is not None
    limit = time.localtime().tm_year + 1
    title, year = [], ""
    words = text.replace("(", " (").replace("[", " [").split()
    for index, word in enumerate(words):
        found = YEAR.match(word)
        if found and index and int(found.group(1)) <= limit:
            year = found.group(1)
            # The last year counts: 'Wonder Woman 1984 (2020)'.
            rest = [YEAR.match(other) for other in words[index + 1:index + 2]]
            if rest and rest[0] and int(rest[0].group(1)) <= limit:
                title.append(word)
                continue
            break
        if index and JUNK.match(word.strip("()[]-")):
            break
        title.append(word)
    plain = " ".join(title)
    plain = re.sub(r"[\(\[][^\)\]]*[\)\]]?", " ", plain)
    plain = re.sub(
        r"\b(stagione|season|episodio|episode)\b.*$",
        "",
        plain,
        flags=re.IGNORECASE)
    plain = re.sub(r"\s+", " ", plain).strip(" -")
    queries = [(plain, year)]
    if year:
        # The number may belong to the title, or the year may be another one.
        queries += [("%s %s" % (plain, year), ""), (plain, "")]
    return [query for query in queries if query[0]], series


def simple(text):
    """Letters and digits only, without accents: to compare titles."""
    text = unicodedata.normalize("NFKD", unicodeText(text or "").lower())
    text = "".join(char if char.isalnum()
                   else " " for char in text if not unicodedata.combining(char))
    return " ".join(text.split())


def fetch(url, limit=MAX_POSTER):
    request = Request(
        url, headers={
            "User-Agent": "Mozilla/5.0 MovieJukebox/Enigma2"})
    response = urlopen(request, timeout=TIMEOUT)
    try:
        return response.read(limit)
    finally:
        response.close()


def apiKey():
    for path in KEY_FILES:
        try:
            with io.open(path, encoding="utf-8") as f:
                key = str(f.readline().strip())
            if key:
                return key
        except (IOError, OSError):
            pass
    return FALLBACK_KEY


def language():
    """'it_IT' of the receiver -> 'it-IT'."""
    try:
        from Components.Language import language as lang
        return (lang.getLanguage() or "en_US").split(".")[0].replace("_", "-")
    except Exception:
        return "en-US"


def ask(path, **parameters):
    parameters["api_key"] = apiKey()
    parameters.setdefault("language", language())
    query = "&".join("%s=%s" % (name, quote(native(unicodeText(value))))
                     for name, value in sorted(parameters.items()))
    return json.loads(fetch("%s%s?%s" % (API, path, query)).decode("utf-8"))


class Result(object):
    def __init__(self, data, kind):
        self.id = data.get("id")
        self.kind = kind  # movie, tv
        self.title = data.get("title") or data.get("name") or ""
        self.original = data.get("original_title") or data.get(
            "original_name") or ""
        self.year = (data.get("release_date")
                     or data.get("first_air_date") or "")[:4]
        self.poster = data.get("poster_path") or ""

    def score(self, title, year):
        """How much it looks like the title of the file: about 1 is the same."""
        wanted = simple(title)
        score = max(
            difflib.SequenceMatcher(
                None,
                wanted,
                simple(name)).ratio() for name in (
                self.title,
                self.original))
        if year and self.year:
            distance = abs(int(year) - int(self.year)
                           ) if self.year.isdigit() else 9
            score += 0.2 if distance == 0 else 0 if distance == 1 else -0.4
        return score


def search(name, tv=False):
    """The results for the name of a file, the best first: [(score, Result)]."""
    queries, series = parseName(name)
    kinds = ("tv", "movie") if tv or series else ("movie", "tv")
    found, seen = [], set()
    for title, year in queries:
        for kind in kinds:
            parameters = {"query": title, "include_adult": "false"}
            if year:
                parameters["year" if kind ==
                           "movie" else "first_air_date_year"] = year
            for data in ask(
                "search/" + kind,
                    **parameters).get("results") or []:
                if (kind, data.get("id")) not in seen:
                    seen.add((kind, data.get("id")))
                    result = Result(data, kind)
                    score = result.score(title, year) - \
                        (0.05 if kind != kinds[0] else 0)
                    found.append((score, result))
        if any(score >= 0.95 for score, _result in found):
            break
    found.sort(key=lambda item: -item[0])
    return found


def sure(name, tv=False):
    """The result for a download without questions, or None: better no poster than a wrong one."""
    _queries, _series = parseName(name)
    known = bool(_queries and _queries[0][1])
    for score, result in search(name, tv)[:1]:
        if score >= (0.8 if known else 0.88):
            return result
    return None


def details(result):
    """(genres, text) in the language of the receiver."""
    path = "%s/%s" % (result.kind, result.id)
    data = ask(path, append_to_response="credits")
    plot = data.get("overview") or ""
    if not plot and not language().startswith("en"):
        plot = ask(path, language="en-US").get("overview") or ""
    people = data.get("credits") or {}
    directors = [person.get("name") for person in people.get(
        "crew") or [] if person.get("job") == "Director"]
    directors = directors or [person.get("name")
                              for person in data.get("created_by") or []]
    cast = [person.get("name") for person in people.get("cast") or []][:4]
    runtime = data.get("runtime") or (data.get("episode_run_time") or [0])[0]
    facts = [result.year]
    if data.get("vote_average"):
        facts.append(u"%.1f/10" % data["vote_average"])
    if runtime:
        facts.append(u"%d min" % runtime)
    lines = [u" - ".join(fact for fact in facts if fact)]
    for caption, names in (
            (_("Directed by"), directors[:2]), (_("Cast"), cast)):
        names = u", ".join(name for name in names if name)
        if names:
            lines.append(u"%s: %s" % (unicodeText(caption), names))
    lines.append(plot)
    # A space separates the tags in the .imdb file.
    genres = ["-".join(genre.get("name", "").split())
              for genre in data.get("genres") or []]
    return [native(genre) for genre in genres if genre], native(
        u"\n".join(" ".join(line.split()) for line in lines if line))


def savePoster(url, target):
    """Downloads a picture; the file appears only when it is complete."""
    data = fetch(url)
    if data[:3] != b"\xff\xd8\xff":
        raise ValueError("not a JPEG picture")
    temporary = target + ".part"
    try:
        with io.open(temporary, "wb") as f:
            f.write(data)
        os.rename(temporary, target)
    except (IOError, OSError) as err:
        try:
            os.remove(temporary)
        except OSError:
            pass
        raise SaveError(str(err))


def download(movie, result, replace=False):
    """Poster in the folder of the film; returns (genres, text)."""
    found = details(result)
    if result.poster and (replace or not movie.icon):
        savePoster(POSTER + str(result.poster), movie.posterFile)
    return found


# Titles that TMDB does not know.
#

def readNotFound():
    try:
        with io.open(NOT_FOUND, encoding="utf-8") as f:
            known = json.load(f)
        now = time.time()
        return dict((name, when)
                    for name, when in known.items() if 0 <= now - when < RETRY)
    except (IOError, OSError, ValueError, AttributeError, TypeError):
        return {}


def writeNotFound(known):
    try:
        with io.open(NOT_FOUND, "wb") as f:
            f.write(json.dumps(known).encode("utf-8"))
    except (IOError, OSError) as err:
        print("[MovieJukebox] Unable to write '%s': %s" % (NOT_FOUND, err))
