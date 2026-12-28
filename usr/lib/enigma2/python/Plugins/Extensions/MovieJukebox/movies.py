# -*- coding: utf-8 -*-
"""The films on the disk: folders, tags, IMDb files, covers.  Works on Python 2 and 3."""
from __future__ import absolute_import
import io
import os
import re
import sys
import time

from . import _

PY3 = sys.version_info[0] >= 3
PLAYABLE = (
    "avi",
    "dat",
    "divx",
    "iso",
    "m2ts",
    "m4a",
    "mkv",
    "mp4",
    "mov",
    "mpg",
    "ts",
    "vob")
SKIP_FOLDERS = ("lost+found", "usr")
PICTURES = (".png", ".jpg", ".jpeg", ".PNG", ".JPG", ".JPEG")
FOLDER_PICTURES = ("cover", "folder", "poster", "movie")
DIGITS = "09"  # The letter of the titles that begin with a digit.
EVERYTHING = "*"


def allTags():
    return "* %s *" % _("All")


def readText(path):
    """Text of a file as enigma2 wants it: str (UTF-8 bytes on Python 2)."""
    try:
        with io.open(path, "r", encoding="utf-8", errors="replace") as f:
            text = f.read()
        return text if PY3 else text.encode("utf-8")
    except (IOError, OSError):
        return ""


def writeText(path, text):
    try:
        with io.open(path, "wb") as f:
            f.write(text.encode("utf-8", "surrogateescape") if PY3 else text)
        return True
    except (IOError, OSError) as err:
        print("[MovieJukebox] Unable to write '%s': %s" % (path, err))
        return False


def firstLetter(name):
    """Letter of the alphabet list a title belongs to."""
    if not PY3:
        name = name.decode("utf-8", "ignore")
    letter = name[:1].upper()
    if not letter:
        return EVERYTHING
    if letter.isdigit():
        return DIGITS
    return letter if PY3 else letter.encode("utf-8")


def extension(name):
    return name.rsplit(".", 1)[1].lower() if "." in name else ""


def naturalKey(text):
    """'Film 2' before 'Film 10'."""
    return [(0, int(part), "") if part.isdigit() else (1, 0, part.lower())
            for part in re.split(r"(\d+)", text) if part]


def splitTags(line):
    return [tag for tag in line.split() if tag != "|"]


class Movie(object):
    def __init__(
            self,
            folder,
            filename,
            name="",
            isDvd=False,
            isDirectory=False,
            isUp=False):
        self.filename = os.path.join(folder, filename)
        self.name = name or filename
        self.isDvd = isDvd
        self.isDirectory = isDirectory
        self.isUp = isUp  # The ".." entry.
        self.code = 0
        self.tags = []
        self.info = ""
        self.size = None
        self.date = 0
        self._icon = None
        if isUp:
            return
        lines = readText(self.filename + ".imdb").split("\n")
        self.tags = splitTags(lines[0])
        self.info = "\n".join(line.replace(" | ", " ").strip()
                              for line in lines[1:] if line.strip())
        try:
            stats = os.stat(
                os.path.join(
                    self.filename,
                    "VIDEO_TS",
                    "VIDEO_TS.IFO") if isDvd else self.filename)
            self.date = stats.st_mtime
            if not isDvd and not isDirectory:
                self.size = stats.st_size
        except OSError:  # A link to a file that is gone, a share that went off.
            pass
        self.letter = firstLetter(self.name)

    @property
    def isSeries(self):
        return self.isDirectory and os.path.exists(self.filename + ".serie")

    @property
    def icon(self):
        """Cover of the film: <file>.png as always, or a picture with the name of the film, or
        cover / folder / poster.jpg in its folder.  Looked for the first time it is shown."""
        if self._icon is None:
            self._icon = "" if self.isUp else self._findIcon()
        return self._icon

    def _findIcon(self):
        if os.path.isfile(self.posterFile):
            # Also the one chosen in place of an older picture.
            return self.posterFile
        bases = [self.filename]
        if self.isDirectory or self.isDvd:
            bases += [os.path.join(self.filename, name)
                      for name in FOLDER_PICTURES]
        else:
            base = os.path.splitext(self.filename)[0]
            bases += [base, base + "-poster"]
        for base in bases:
            for picture in PICTURES:
                if os.path.isfile(base + picture):
                    return base + picture
        return ""

    @property
    def posterFile(self):
        """Where a downloaded poster is saved: film.jpg next to film.mkv, poster.jpg in a folder."""
        if self.isDirectory or self.isDvd:
            return os.path.join(self.filename, "poster.jpg")
        return os.path.splitext(self.filename)[0] + ".jpg"

    @property
    def incomplete(self):
        """Without a poster or a plot."""
        return not self.isUp and (not self.icon or not self.info)

    def forgetIcon(self):
        self._icon = None

    def facts(self):
        """Size and date, for the line under the plot."""
        parts = []
        if self.size is not None:
            size = self.size / 1048576.0
            parts.append(
                "%.1f GB" %
                (size / 1024) if size >= 1024 else "%d MB" %
                size)
        if self.date:
            parts.append(time.strftime("%d.%m.%Y", time.localtime(self.date)))
        return parts

    def searchName(self):
        """Title for IMDb, without the file extension."""
        if self.isDvd or self.isDirectory or extension(
                self.name) not in PLAYABLE:
            return self.name
        return os.path.splitext(self.name)[0]

    def setImdb(self, tags, info=None):
        """Writes the .imdb file: tags on the first line, then the text."""
        if info is None:
            info = "\n".join(readText(self.filename + ".imdb").split("\n")[1:])
        self.tags = list(tags)
        self.info = "\n".join(line.replace(" | ", " ").strip()
                              for line in info.split("\n") if line.strip())
        return writeText(
            self.filename + ".imdb", "%s\n%s" %
            (" ".join(tags), info))


class MovieScanner(object):
    def __init__(self):
        self.root = True
        self.currDir = ""  # "": the bookmarks.
        self.trail = []  # Folders gone through to get here.
        self.movies = []
        self.letters = [EVERYTHING]
        self.tags = [allTags()]

    def scan(self, folders, subfolders, order):
        """Reads the folders of the bookmarks, or the folder opened from them."""
        self.movies = []
        seen = set()
        for folder in ([self.currDir] if self.currDir else folders):
            real = os.path.realpath(folder)
            if real in seen:
                continue  # The same bookmark twice.
            seen.add(real)
            try:
                names = os.listdir(folder)
            except OSError:
                continue
            for name in names:
                movie = self.entry(folder, name, subfolders)
                if movie is not None:
                    self.movies.append(movie)
        self.sort(order)
        self.letters = [EVERYTHING] + \
            sorted(set(movie.letter for movie in self.movies))
        self.collectTags()

    def collectTags(self):
        self.tags = [allTags()] + sorted(set(
            tag for movie in self.movies for tag in movie.tags), key=lambda tag: tag.lower())

    @staticmethod
    def entry(folder, name, subfolders):
        path = os.path.join(folder, name)
        if name.startswith("."):
            return None
        if os.path.isdir(path):
            if os.path.isfile(os.path.join(path, "VIDEO_TS", "VIDEO_TS.IFO")):
                return Movie(folder, name, isDvd=True)
            if subfolders and name not in SKIP_FOLDERS:
                return Movie(folder, name, isDirectory=True)
            return None
        ext = extension(name)
        if ext not in PLAYABLE:
            return None
        title = ""
        if ext == "ts":  # Title of the recording.
            lines = readText(path + ".meta").split("\n")
            title = lines[1].strip() if len(lines) > 1 else ""
        return Movie(folder, name, title)

    def sort(self, order):
        by, way = order.split("_")
        self.movies.sort(
            key=(
                lambda movie: movie.date) if by == "date" else (
                lambda movie: naturalKey(
                    movie.name)),
            reverse=way == "desc")
        base = 101 if len(self.movies) <= 899 else 1001
        for index, movie in enumerate(self.movies):
            movie.code = base + index

    def filtered(self, letter, tag):
        found = [
            movie for movie in self.movies if letter in (
                EVERYTHING, movie.letter) and (
                tag == allTags() or tag in movie.tags)]
        # The way back is there whatever the letter and the tag are.
        return ([Movie("", "", "..", isDirectory=True, isUp=True)]
                if self.currDir else []) + found

    def enter(self, folder):
        self.trail.append(self.currDir)
        self.currDir = folder

    def leave(self):
        """Up one folder; returns the folder left."""
        left = self.currDir
        self.currDir = self.trail.pop() if self.trail else ""
        return left

    @staticmethod
    def playlist(folder):
        """Files to play one after the other: the only film of a folder, a series (marked by the
        user) or the parts of a film (cd1, cd2...).  Empty: the folder is to be opened."""
        try:
            names = [name for name in os.listdir(folder) if extension(
                name) in PLAYABLE and extension(name) != "iso" and not name.startswith(".")]
        except OSError:
            return []
        if len(names) < 2 or os.path.exists(
                folder +
                ".serie") or all(
                name.lower().startswith("cd") for name in names):
            return [
                os.path.join(
                    folder,
                    name) for name in sorted(
                    names,
                    key=naturalKey)]
        return []
