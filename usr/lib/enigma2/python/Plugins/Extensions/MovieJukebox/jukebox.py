# -*- coding: utf-8 -*-
# Movie Jukebox by AliAbdul
"""The jukebox: the films as covers in the windows of a neon cabinet."""
from __future__ import absolute_import
import io
from os import listdir, remove
from os.path import basename, dirname, isfile, splitext
from shutil import rmtree
import time

from Components.ActionMap import ActionMap, NumberActionMap
from Components.config import config
from Components.Label import Label
from Components.Pixmap import Pixmap
from enigma import ePicLoad, ePoint, eServiceCenter, eTimer
from Screens.ChoiceBox import ChoiceBox
from Screens.LocationBox import LocationBox, MovieLocationBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from Tools.Directories import fileExists, resolveFilename, SCOPE_PLUGINS
from Tools.LoadPixmap import LoadPixmap
from Tools.NumericalTextInput import NumericalTextInput
from twisted.internet import threads

from . import _, isDreamOS, tmdb
from .movies import DIGITS, PLAYABLE, MovieScanner, allTags, extension, splitTags
from .player import JukeboxPlayer, movieRef
from .settings import NEON, SORTS, cfg
from .skin import CELLS, COLUMNS, FLAT, LETTERS, X, Y, buildSkin, cellPosition, image
from .updater import UpdateNotifier, settings as updates

FILMS, ALPHABET, TAGS = 0, 1, 2  # What the arrows move.
REEL_FRAMES, BUBBLE_FRAMES, MARQUEE_FRAMES = 12, 8, 4
TICK = 100  # ms
INFO_LINES, INFO_COLUMNS = 5, 46  # Size of a page of the plot.
INFO_TIME = 7000
CODE_TIMEOUT = 3000
DECODE_TIMEOUT = 5000  # A picture that can't be read must not stop the others.
MAX_ERRORS = 3  # Network errors in a row: stop the downloads.
ERRORS = (OSError, IOError)


def installed(plugin):
    path = resolveFilename(SCOPE_PLUGINS) + "/Extensions/%s/plugin.py" % plugin
    return fileExists(path) or fileExists(path + "c") or fileExists(path + "o")


def pages(text):
    """The plot in pages of INFO_LINES lines.  A line break only where the text has one: the
    others are left to the label, that knows the real width of the letters."""
    lines = []  # (text, end of the line)
    for paragraph in text.split("\n"):
        line = ""
        for word in paragraph.split():
            if line and len(line) + 1 + len(word) > INFO_COLUMNS:
                lines.append((line, " "))
                line = word
            else:
                line = (line + " " + word).strip()
        if line:
            lines.append((line, "\n"))
    return ["".join(line + end for line, end in lines[i:i + INFO_LINES]).strip()
            for i in range(0, len(lines), INFO_LINES)] or [""]


class JukeboxLocations(LocationBox):
    def __init__(self, session):
        LocationBox.__init__(
            self,
            session,
            _("Please select the locations..."),
            "",
            "/media",
            cfg.locations)
        self.skinName = "LocationBox"


class MovieJukebox(Screen):
    def __init__(self, session):
        self.skin = buildSkin()
        Screen.__init__(self, session)
        self.skinName = "MovieJukebox"
        self.setTitle(_("Movie Jukebox"))
        self.closing = False
        self.working = True
        self.connections = []
        self.scanner = MovieScanner()
        self.view = []
        self.index = 0
        self.page = -1
        self.focus = FILMS
        self.letter = 0
        self.tag = 0
        self.typed = ""
        self.phone = None  # Letters on the number keys.
        self.images = {}
        self.jobs = []  # Covers to decode: (widget, movie).
        self.job = None
        self.infoPages = [""]
        self.infoPage = 0
        self.tick = 0
        self.selectAfterScan = None
        self.wanted = []  # Films to complete from TMDB.
        self.total = 0
        self.errors = 0
        self.downloading = False
        self.asked = False
        self.skipped = set()  # Folders of different films.
        self.notFound = tmdb.readNotFound()
        self.lastservice = self.playingService()
        for name in ["stageText",
                     "kind",
                     "title",
                     "tags",
                     "info",
                     "facts",
                     "tagCaption",
                     "tag",
                     "tagCount",
                     "codeCaption",
                     "code",
                     "status",
                     "empty"] + ["letter%d" % i for i in range(LETTERS)] + ["%s%d" % (kind,
                                                                                      i) for i in range(CELLS) for kind in ("text",
                                                                                                                            "code",
                                                                                                                            "name")]:
            self[name] = Label("")
        for name in ["bubblesLeft",
                     "bubblesRight",
                     "reel",
                     "marquee",
                     "stageFilm",
                     "cover",
                     "tagFocus",
                     "letterKey",
                     "ring"] + ["%s%d" % (kind,
                                          i) for i in range(CELLS) for kind in ("film",
                                                                                "cover",
                                                                                "strip")]:
            self[name] = Pixmap()
        numbers = dict((str(digit), self.keyNumber) for digit in range(10))
        numbers.update({
            "back": self.keyExit,
            "ok": self.keyOk,
            "left": self.keyLeft,
            "right": self.keyRight,
            "up": self.keyUp,
            "down": self.keyDown,
            "previousList": lambda: self.setFocus((self.focus - 1) % 3),
            "nextList": lambda: self.setFocus((self.focus + 1) % 3),
            "doPathSelect": self.selectPath,
            "searchImdb": self.searchOnline,
            "showMenu": self.showMenu,
            "channelUp": lambda: self.moveTag(1),
            "channelDown": lambda: self.moveTag(-1)})
        self["actions"] = NumberActionMap(["MovieJukeboxActions"], numbers, -1)
        self["colorActions"] = ActionMap(["ColorActions"], {
            "red": self.deleteMovie,
            "green": self.quickList,
            "yellow": self.nextSort,
            "blue": self.chooseTag}, -1)
        self.picload = ePicLoad()
        self.connect(self.picload.PictureData, self.decoded)
        self.animationTimer = self.newTimer(self.animate)
        self.coverTimer = self.newTimer(self.loadCovers)
        self.decodeTimer = self.newTimer(self.decodeFailed)
        self.codeTimer = self.newTimer(self.typingEnded)
        self.infoTimer = self.newTimer(self.nextInfoPage)
        self.scanTimer = self.newTimer(self.scanNow)
        self.onLayoutFinish.append(self.layoutFinished)
        self.onLayoutFinish.append(UpdateNotifier(self).start)
        self.onClose.append(self.cleanup)

    # Enigma2 of the different images.
    #
    def connect(self, signal, function):
        """DreamOS signals have connect() and the connection must be kept; the others a list."""
        if isDreamOS and hasattr(signal, "connect"):
            self.connections.append(signal.connect(function))
        else:
            signal.get().append(function)

    def newTimer(self, function):
        timer = eTimer()
        if isDreamOS and hasattr(timer, "timeout"):
            self.connections.append(timer.timeout.connect(function))
        else:
            timer.callback.append(function)
        return timer

    def playingService(self):
        nav = self.session.nav
        for name in (
            "getCurrentlyPlayingServiceOrGroup",
                "getCurrentlyPlayingServiceReference"):
            if hasattr(nav, name):
                return getattr(nav, name)()
        return None

    def layoutFinished(self):
        self["tagCaption"].setText(_("GENRE"))
        self.showDownload()
        neon = cfg.neon.value
        self.picture("ring", "keys/ring_" + neon)
        self.picture("tagFocus", "keys/box_" + neon)
        self.picture("reel", "reel/reel_00")
        self.picture("marquee", "marquee/marquee_0")
        self.picture("bubblesLeft", "bubbles/bubbles_0")
        self.picture("bubblesRight", "bubbles/bubbles_0")
        if cfg.animation.value:
            self.animationTimer.start(TICK, False)
        self.scan()

    def cleanup(self):
        self.closing = True
        for timer in (
                self.animationTimer,
                self.coverTimer,
                self.decodeTimer,
                self.codeTimer,
                self.infoTimer,
                self.scanTimer):
            timer.stop()
        self.jobs = []
        self.wanted = []
        self.images.clear()

    # Pictures.
    #
    def picture(self, widget, name):
        """Shows a picture of the cabinet (kept while the jukebox is open)."""
        pixmap = self.images.get(name)
        if pixmap is None:
            pixmap = self.images[name] = LoadPixmap(image(name))
        if pixmap is not None and self[widget].instance is not None:
            self[widget].instance.setPixmap(pixmap)
            self[widget].show()

    def move(self, widget, x, y):
        self[widget].instance.move(ePoint(X(x), Y(y)))

    def animate(self):
        if self.closing or not getattr(self, "shown", True):
            return  # Under the player: nothing to draw.
        self.tick += 1
        self.picture("reel", "reel/reel_%02d" % (self.tick % REEL_FRAMES))
        if self.tick % 2 == 0:
            for side in ("bubblesLeft", "bubblesRight"):
                self.picture(
                    side, "bubbles/bubbles_%d" %
                    (self.tick // 2 %
                     BUBBLE_FRAMES))
        if self.tick % 3 == 0:
            self.picture(
                "marquee",
                "marquee/marquee_%d" %
                (self.tick //
                 3 %
                 MARQUEE_FRAMES))

    def loadCovers(self):
        """Decodes the covers one after the other, the one on the stage first."""
        if self.job is not None or self.closing:
            return
        while self.jobs:
            widget, movie = self.jobs.pop(0)
            size = self[widget].instance.size()
            self.job = (widget, movie)
            try:
                self.picload.setPara(
                    (size.width(), size.height(), 1, 1, False, 1, FLAT))
                self.decodeTimer.start(DECODE_TIMEOUT, True)
                if self.picload.startDecode(movie.icon) == 0:
                    return  # decoded() comes next.
            except Exception as err:
                print("[MovieJukebox] Unable to read '%s': %s" % (movie.icon, err))
            self.decodeTimer.stop()
            self.job = None

    def decodeFailed(self):
        if self.job is not None:
            print("[MovieJukebox] Unable to read '%s'" % self.job[1].icon)
            self.job = None
            self.loadCovers()

    def decoded(self, picInfo=None):
        if self.job is None:
            return
        self.decodeTimer.stop()
        (widget, movie), self.job = self.job, None
        pointer = self.picload.getData()
        if self.closing:
            return
        if pointer is not None and self.movieOf(widget) is movie:
            self[widget].instance.setPixmap(pointer)
            self[widget].show()
            # The cover takes the place of the film and its title.
            film, text = ("stageFilm", "stageText") if widget == "cover" else (
                "film" + widget[5:], "text" + widget[5:])
            self[film].hide()
            self[text].hide()
        self.coverTimer.start(1, True)

    def movieOf(self, widget):
        """The film a cover widget is showing now."""
        if widget == "cover":
            return self.current()
        index = self.page * CELLS + int(widget[5:])
        return self.view[index] if index < len(self.view) else None

    # The films.
    #
    def scan(self, select=None):
        """Reads the folders; the message is drawn before a slow disk stops everything."""
        self.working = True
        self.selectAfterScan = select
        self.showView([], _("Putting the films in place..."))
        self.scanTimer.start(20, True)

    def folders(self):
        mode = cfg.bookmarks.value
        if mode == "selected":
            return [config.movielist.last_videodir.value]
        if mode == "user":
            return list(cfg.locations.value or [])
        return list(config.movielist.videodirs.value or []) or [
            config.movielist.last_videodir.value]

    def scanNow(self):
        if self.closing:
            return
        self.scanner.scan(
            self.folders(),
            cfg.show_subdirs.value,
            cfg.sort.value)
        self.letter = self.tag = 0
        self.focus = FILMS
        self.working = False
        self.filter(self.selectAfterScan)
        self.completeFilms()

    def filter(self, select=None):
        """Shows the films of the chosen letter and genre; select: path of the film to stay on."""
        letters, tags = self.scanner.letters, self.scanner.tags
        self.letter = min(self.letter, len(letters) - 1)
        self.tag = min(self.tag, len(tags) - 1)
        movies = self.scanner.filtered(letters[self.letter], tags[self.tag])
        index = next((i for i, movie in enumerate(movies)
                     if select and movie.filename == select), None)
        if index is None:
            # On the first film, not on "back".
            index = 1 if len(movies) > 1 and movies[0].isUp else 0
        if not self.scanner.movies:
            text = _("No films found.") + "\n" + \
                _("MENU: choose the folders of your films.")
        else:
            text = _("No films with this letter and genre.")
        self.showView(movies, text, index)

    def showView(self, movies, text, index=0):
        self.view = movies
        self.index = index
        self.page = -1
        self["empty"].setText("" if movies else text)
        self.showRail()
        self.showSelection()

    def current(self):
        return self.view[self.index] if 0 <= self.index < len(
            self.view) else None

    def currentPath(self):
        movie = self.current()
        return movie.filename if movie else None

    def showSelection(self):
        """Page of covers, ring and stage for the selected film."""
        page = self.index // CELLS
        if page != self.page:
            self.page = page
            self.showPage()
        if self.view and self.focus == FILMS:
            x, y = cellPosition(self.index % CELLS)
            self.move("ring", x, y - 2)
            self["ring"].show()
        else:
            self["ring"].hide()
        self.showStage()
        self["status"].setText("%d / %d" %
                               (self.index + 1, len(self.view)) if self.view else "")
        if not self.typed:
            self.showCode()

    @staticmethod
    def filmPicture(movie):
        return "up" if movie.isUp else "dvd" if movie.isDvd else "dir" if movie.isDirectory else "movie"

    def showPage(self):
        self.jobs = []
        for cell in range(CELLS):
            index = self.page * CELLS + cell
            names = [
                "%s%d" %
                (kind,
                 cell) for kind in (
                    "film",
                    "cover",
                    "strip",
                    "text",
                    "code",
                    "name")]
            film, cover, strip, text, code, name = names
            self[cover].hide()
            if index >= len(self.view):
                for widget in names:
                    self[widget].hide()
                continue
            movie = self.view[index]
            self.picture(film, "covers/cover_" + self.filmPicture(movie))
            self.picture(
                strip, "strips/strip_series" if movie.isSeries else "strips/strip")
            title = _("Back") if movie.isUp else movie.searchName()
            for widget, value in (
                (text, title), (name, title), (code, "" if movie.isUp else str(
                    movie.code))):
                self[widget].setText(value)
                self[widget].show()
            if movie.icon:
                self.jobs.append((cover, movie))
        self.coverTimer.start(1, True)

    def showStage(self):
        movie = self.current()
        self["cover"].hide()
        self.jobs = [job for job in self.jobs if job[0] != "cover"]
        self.infoTimer.stop()
        self.picture("stageFilm", "covers/stage_" +
                     (self.filmPicture(movie) if movie else "movie"))
        self["stageText"].show()
        if movie is None or movie.isUp:
            self["stageText"].setText(_("Back") if movie else "")
            self["kind"].setText("")
            self["title"].setText(_("Back") if movie else _("Movie Jukebox"))
            for name in ("tags", "info", "facts"):
                self[name].setText("")
            return
        title = movie.searchName()
        kind = _("Series") if movie.isSeries else _(
            "Folder") if movie.isDirectory else "DVD" if movie.isDvd else _("Film")
        self["stageText"].setText(title)
        self["kind"].setText("%s  -  %d" % (kind, movie.code))
        self["title"].setText(title)
        self["tags"].setText(", ".join(movie.tags))
        extended = cfg.show_extralabel.value
        self["facts"].setText("  -  ".join(movie.facts()) if extended else "")
        self.infoPages = pages(movie.info if extended else "")
        self.infoPage = 0
        self["info"].setText(self.infoPages[0])
        if len(self.infoPages) > 1:
            self.infoTimer.start(INFO_TIME, False)
        if movie.icon:
            self.jobs.insert(0, ("cover", movie))
            # Not for every film while the arrow is held down.
            self.coverTimer.start(150, True)

    def nextInfoPage(self):
        self.infoPage = (self.infoPage + 1) % len(self.infoPages)
        self["info"].setText(self.infoPages[self.infoPage])

    # Alphabet and genres.
    #
    def showRail(self):
        """Letters on the rail; with more of them than keys, the ones around the chosen letter."""
        letters, tags = self.scanner.letters, self.scanner.tags
        first = max(0, min(self.letter - LETTERS // 2, len(letters) - LETTERS))
        for key in range(LETTERS):
            letter = letters[first + key] if first + key < len(letters) else ""
            self["letter%d" % key].setText(
                "0-9" if letter == DIGITS else letter)
        self.picture(
            "letterKey",
            "keys/letter_" +
            cfg.neon.value if self.focus == ALPHABET else "keys/letter")
        self.move("letterKey", 160 + (self.letter - first) * 46, 556)
        tag = tags[min(self.tag, len(tags) - 1)]
        self["tag"].setText(_("All") if tag == allTags() else tag)
        self["tagCount"].setText("%d / %d" % (self.tag + 1, len(tags)))
        if self.focus == TAGS:
            self["tagFocus"].show()
        else:
            self["tagFocus"].hide()

    def setFocus(self, focus):
        if not self.working:
            self.focus = focus
            self.showRail()
            self.showSelection()

    def moveLetter(self, step):
        self.letter = (self.letter + step) % len(self.scanner.letters)
        self.filter(self.currentPath())

    def moveTag(self, step):
        if not self.working:
            self.tag = (self.tag + step) % len(self.scanner.tags)
            self.filter(self.currentPath())

    def chooseTag(self):
        if not self.working:
            choices = [(_("All") if tag == allTags() else tag, index)
                       for index, tag in enumerate(self.scanner.tags)]
            self.session.openWithCallback(
                self.tagChosen,
                ChoiceBox,
                title=_("Which genre?"),
                list=choices,
                selection=self.tag)

    def tagChosen(self, choice=None):
        if choice:
            self.tag = choice[1]
            self.filter(self.currentPath())

    # Keys.
    #
    def select(self, index):
        if not self.working and self.view:
            self.index = max(0, min(index, len(self.view) - 1))
            self.showSelection()

    def keyLeft(self):
        self.horizontal(-1)

    def keyRight(self):
        self.horizontal(1)

    def horizontal(self, step):
        if self.working:
            return
        if self.focus == FILMS and self.view:
            self.select((self.index + step) % len(self.view))
        elif self.focus == ALPHABET:
            self.moveLetter(step)
        elif self.focus == TAGS:
            self.moveTag(step)

    def keyUp(self):
        if self.focus == FILMS and self.index >= COLUMNS:
            self.select(self.index - COLUMNS)
        elif self.focus != TAGS:
            self.setFocus(self.focus + 1)  # First row -> alphabet -> genres.

    def keyDown(self):
        if self.focus != FILMS:
            self.setFocus(self.focus - 1)
        elif self.index // COLUMNS < (len(self.view) - 1) // COLUMNS:
            self.select(self.index + COLUMNS)

    def keyExit(self):
        if self.typed:
            self.typed = ""
            self.showCode()
        elif self.focus != FILMS:
            self.setFocus(FILMS)
        elif self.scanner.currDir and not self.working:
            self.leaveFolder()
        else:
            self.close()

    def keyOk(self):
        if self.working:
            return
        if self.focus != FILMS:
            self.setFocus(FILMS)
        elif self.current() is not None:
            self.open(self.current())

    def keyNumber(self, number):
        if self.working:
            return
        if cfg.numbers.value == "letter":
            self.typeLetter(number)
            return
        if not self.scanner.movies:
            return
        size = len(str(self.scanner.movies[0].code))
        self.typed += str(number)
        self["code"].setText(" ".join(self.typed.ljust(size, "_")))
        self.codeTimer.start(CODE_TIMEOUT, True)
        if len(self.typed) < size:
            return
        code, self.typed = int(self.typed), ""
        movie = next(
            (movie for movie in self.scanner.movies if movie.code == code),
            None)
        if movie is None:
            self["code"].setText("- - -")
            self.codeTimer.start(1200, True)
            return
        self.codeTimer.stop()
        self.focus = FILMS
        if movie not in self.view:
            self.letter = self.tag = 0
        self.filter(movie.filename)
        self.open(movie)

    def typeLetter(self, number):
        """0: first film.  2-9: the letters as on a phone; the last one shown is taken."""
        if number == 0:
            self.focus = FILMS
            self.select(0)
            return
        if self.phone is None:
            self.phone = NumericalTextInput(handleTimeout=False)
            self.phone.setUseableChars(u"1234567890ABCDEFGHIJKLMNOPQRSTUVWXYZ")
        letter = self.phone.getKey(number)
        if letter:
            self.typed = str(letter)
            self["code"].setText(self.typed)
            self.codeTimer.start(1000, True)

    def typingEnded(self):
        typed, self.typed = self.typed, ""
        if cfg.numbers.value == "letter" and typed:
            self.phone.nextKey()
            letter = DIGITS if typed.isdigit() else typed
            if letter in self.scanner.letters:
                self.letter = self.scanner.letters.index(letter)
                self.focus = FILMS
                self.filter()
        self.showCode()

    def showCode(self):
        movie = self.current()
        self["code"].setText(
            str(movie.code) if movie and not movie.isUp else "- - -")

    # Opening a film or a folder.
    #
    def open(self, movie):
        if movie.isUp:
            self.leaveFolder()
        elif movie.isDirectory:
            playlist = self.scanner.playlist(movie.filename)
            if playlist:
                self.play(playlist)
            else:
                self.scanner.enter(movie.filename)
                self.scan()
        elif movie.isDvd or movie.filename.lower().endswith(".iso"):
            try:
                from Plugins.Extensions.DVDPlayer.plugin import DVDPlayer
            except ImportError:
                self.session.open(
                    MessageBox,
                    _("DVDPlayer is not installed!"),
                    MessageBox.TYPE_INFO)
                return
            self.session.openWithCallback(
                self.playerClosed, DVDPlayer, None, [
                    movie.filename])
        else:
            self.play([movie.filename])

    def play(self, playlist):
        self.session.openWithCallback(
            self.playerClosed, JukeboxPlayer, playlist)

    def playerClosed(self, *args):
        if self.lastservice is not None:
            self.session.nav.playService(self.lastservice)

    def leaveFolder(self):
        self.scan(select=self.scanner.leave())

    # Menu.
    #
    def showMenu(self):
        if self.working:
            return
        movie = self.current()
        film = movie is not None and not movie.isUp
        choices = []
        if film:
            choices.append((_("Tag Editor"), self.tagEditor))
            choices.append((_("Search poster and plot"), self.searchOnline))
            if installed("IMDb"):
                choices.append((_("Search IMDb"), self.searchImdb))
            if movie.isDirectory:
                choices.append((_("Remove series marker") if movie.isSeries else _(
                    "Mark as series"), self.switchSeries))
            if movie.filename.endswith(
                    ".ts") and not movie.isDirectory and not movie.isDvd:
                if installed("CutListEditor"):
                    choices.append((_("Cutlist Editor"), self.cutlistEditor))
                if installed("DVDBurn"):
                    choices.append((_("Burn to DVD..."), self.burnDVD))
            choices.append((_("Delete movie"), self.deleteMovie))
        choices += [
            (_("Download the missing posters and plots"), self.downloadMissing),
            (_("Automatic download") + ": " + (_("yes") if cfg.online.value == "yes" else _("no")), self.switchOnline),
            (_("Quick list"), self.quickList),
            (_("Sort by name ascending"), lambda: self.sortBy("name_asc")),
            (_("Sort by name descending"), lambda: self.sortBy("name_desc")),
            (_("Sort by date ascending"), lambda: self.sortBy("date_asc")),
            (_("Sort by date descending"), lambda: self.sortBy("date_desc")),
            (_("Select movie path"), self.selectPath),
            (_("Show movies from selected bookmark"), lambda: self.showFrom("selected")),
            (_("Show movies from all bookmarks"), lambda: self.showFrom("all")),
            (_("Show movies from user selected locations"), lambda: self.showFrom("user")),
            (_("Select user locations"), self.selectLocations),
            (_("Don't show extended informations") if cfg.show_extralabel.value else _("Show extended informations"), self.switchInfo),
            (_("Don't show sub directories") if cfg.show_subdirs.value else _("Show sub directories"), self.switchFolders),
            (_("Number keys") + ": " + cfg.numbers.getText(), self.switchNumbers),
            (_("Neon colour") + ": " + cfg.neon.getText(), self.chooseNeon),
            (_("Stop the moving parts") if cfg.animation.value else _("Start the moving parts"), self.switchAnimation),
            (_("Notify new versions") + ": " + (_("yes") if updates.notify.value else _("no")), self.switchNotify)]
        self.session.openWithCallback(
            self.menuChosen,
            ChoiceBox,
            title=_("Select..."),
            list=choices)

    def menuChosen(self, choice=None):
        if choice:
            choice[1]()

    @staticmethod
    def store(setting, value):
        setting.value = value
        setting.save()

    def sortBy(self, order):
        self.store(cfg.sort, order)
        self.scanner.sort(order)
        self.filter(self.currentPath())

    def nextSort(self):
        if not self.working:
            order = SORTS[(SORTS.index(cfg.sort.value) + 1) % len(SORTS)]
            self.sortBy(order)
            self["status"].setText({"name_asc": "A > Z",
                                    "name_desc": "Z > A",
                                    "date_asc": _("oldest first"),
                                    "date_desc": _("newest first")}[order])

    def showFrom(self, mode):
        self.store(cfg.bookmarks, mode)
        self.fromTheTop()

    def fromTheTop(self):
        self.scanner.currDir = ""
        self.scanner.trail = []
        self.scan()

    def switchFolders(self):
        self.store(cfg.show_subdirs, not cfg.show_subdirs.value)
        self.scan()

    def switchInfo(self):
        self.store(cfg.show_extralabel, not cfg.show_extralabel.value)
        self.showStage()

    def switchNumbers(self):
        self.store(
            cfg.numbers,
            "letter" if cfg.numbers.value == "code" else "code")

    def switchAnimation(self):
        self.store(cfg.animation, not cfg.animation.value)
        if cfg.animation.value:
            self.animationTimer.start(TICK, False)
        else:
            self.animationTimer.stop()

    def chooseNeon(self):
        self.session.openWithCallback(
            self.neonChosen, ChoiceBox, title=_("Neon colour"), list=[
                (text, key) for key, text in NEON])

    def neonChosen(self, choice=None):
        if choice and choice[1] != cfg.neon.value:
            self.store(cfg.neon, choice[1])
            self.session.open(
                MessageBox,
                _("The new neon lights up the next time you open the jukebox."),
                MessageBox.TYPE_INFO,
                timeout=6)

    def selectPath(self):
        if not self.working:
            self.session.openWithCallback(
                self.pathSelected,
                MovieLocationBox,
                _("Please select the movie path..."),
                config.movielist.last_videodir.value)

    def pathSelected(self, path=None):
        if path:
            self.store(config.movielist.last_videodir, path)
            self.showFrom("selected")

    def selectLocations(self):
        self.session.openWithCallback(self.locationsSelected, JukeboxLocations)

    def locationsSelected(self, *args):
        self.showFrom("user")

    def quickList(self):
        if not self.working:
            films = [("%d  %s" % (movie.code, movie.searchName()), movie)
                     for movie in self.scanner.movies if not movie.isDirectory]
            if films:
                self.session.openWithCallback(
                    self.quickChosen, ChoiceBox, title=_("Select..."), list=films)

    def quickChosen(self, choice=None):
        if choice:
            self.open(choice[1])

    def switchSeries(self):
        """A series is played one episode after the other."""
        movie = self.current()
        marker = movie.filename + ".serie"
        try:
            if isfile(marker):
                remove(marker)
            else:
                io.open(marker, "wb").close()
        except ERRORS as err:
            self.failed(err)
        self.page = -1
        self.showSelection()

    def failed(self, err):
        self.session.open(
            MessageBox,
            "%s\n%s" %
            (_("The disk does not accept the change."),
             err),
            MessageBox.TYPE_ERROR,
            timeout=8)

    def deleteMovie(self):
        movie = self.current()
        if self.working or movie is None or movie.isUp:
            return
        text = _("Delete this title?") + "\n" + movie.searchName()
        if movie.isDirectory:
            text += "\n" + \
                _("The folder and everything in it will be deleted.")
        # The film is kept here: the selection can't change what is deleted.
        self.session.openWithCallback(
            lambda answer: self.deleteConfirmed(
                movie,
                answer),
            MessageBox,
            text,
            MessageBox.TYPE_YESNO,
            default=False)

    def deleteConfirmed(self, movie, answer):
        if not answer:
            return
        try:
            if movie.isDvd or movie.isDirectory:
                rmtree(movie.filename)
            else:
                offline = None
                # With its cuts, events and other files.
                if movie.filename.lower().endswith(".ts"):
                    offline = eServiceCenter.getInstance().offlineOperations(movieRef(movie.filename))
                if offline is None or offline.deleteFromDisk(0):
                    remove(movie.filename)
        except ERRORS as err:
            self.failed(err)
            return
        for extra in (".imdb", ".png", ".jpg", ".serie"):
            if isfile(movie.filename + extra):
                try:
                    remove(movie.filename + extra)
                except ERRORS as err:
                    print("[MovieJukebox] Unable to delete '%s%s': %s" % (
                        movie.filename, extra, err))
        if not (movie.isDvd or movie.isDirectory):
            self.deletePoster(movie)
        near = self.view[min(self.index + 1, len(self.view) - 1)
                         ].filename if self.view else None
        self.scan(select=near)

    @staticmethod
    def deletePoster(movie):
        """film.jpg, unless another film has the same name (film.avi, film.mkv)."""
        base = splitext(basename(movie.filename))[0]
        try:
            others = [name for name in listdir(dirname(movie.filename)) if splitext(name)[
                0] == base and extension(name) in PLAYABLE]
            if not others and isfile(movie.posterFile):
                remove(movie.posterFile)
        except ERRORS as err:
            print("[MovieJukebox] Unable to delete '%s': %s" % (
                movie.posterFile, err))

    # Posters and plots from TMDB, one film at a time.
    #
    def showDownload(self, text=None):
        """On the selection display: the films done, or its usual caption."""
        if text is None and self.total and self.downloading:
            text = "%s %d / %d" % (_("DOWNLOAD"),
                                   self.total - len(self.wanted),
                                   self.total)
        self["codeCaption"].setText(text or _("SELECTION"))

    def isActive(self):
        """No other screen on top: a question can be opened."""
        return not self.closing and getattr(self, "execing", True)

    def completeFilms(self):
        """After reading the folders: goes on by itself, or asks the first time."""
        mode = cfg.online.value
        if mode == "no" or self.closing:
            return
        missing = [movie for movie in self.scanner.movies if movie.incomplete and movie.searchName(
        ) not in self.notFound and movie.filename not in self.skipped]
        if not missing:
            return
        if mode == "yes":
            self.startDownload(missing)
        elif not self.asked and self.isActive():
            self.asked = True
            text = _("Some films have no poster or no plot.") + "\n" + \
                _("Download them from TMDB into the folders of the films?")
            self.session.openWithCallback(lambda answer: self.onlineAnswered(
                answer, missing), MessageBox, text, MessageBox.TYPE_YESNO)

    def onlineAnswered(self, answer, missing):
        self.store(cfg.online, "yes" if answer else "no")
        if answer:
            self.startDownload(missing)

    def switchNotify(self):
        self.store(updates.notify, not updates.notify.value)

    def switchOnline(self):
        self.store(cfg.online, "no" if cfg.online.value == "yes" else "yes")
        if cfg.online.value == "yes":
            self.completeFilms()
        else:
            # The film that is being downloaded is the last one.
            self.wanted = []

    def downloadMissing(self):
        """From the menu: also the titles not found the last time."""
        missing = [movie for movie in self.scanner.movies if movie.incomplete]
        if missing:
            self.startDownload(missing)
        else:
            self.session.open(
                MessageBox,
                _("Every film has its poster and its plot."),
                MessageBox.TYPE_INFO,
                timeout=6)

    def startDownload(self, movies):
        self.wanted = list(movies)
        self.total = len(movies)
        self.errors = 0
        self.nextDownload()

    def nextDownload(self):
        if self.downloading or self.closing:
            return
        if not self.wanted:
            self.total = 0
            tmdb.writeNotFound(self.notFound)
            self.showDownload()
            return
        movie = self.wanted.pop(0)
        self.downloading = True
        self.showDownload()

        def work():
            if movie.isDirectory:
                # A folder of different films has no poster of its own.
                if not self.scanner.playlist(movie.filename):
                    return "skip"
            result = tmdb.sure(movie.searchName(), movie.isSeries)
            return tmdb.download(movie, result) if result else None
        threads.deferToThread(work).addCallbacks(
            lambda found: self.downloaded(
                movie, found), lambda failure: self.downloadFailed(
                movie, failure))

    def downloaded(self, movie, found):
        self.downloading = False
        if found != "skip":  # The network was used, and it answers.
            self.errors = 0
        if found is None:
            self.notFound[movie.searchName()] = int(time.time())
        elif found == "skip":
            self.skipped.add(movie.filename)
        elif not self.filmCompleted(movie, found):
            self.wanted = []  # The disk does not accept files.
        elif movie.incomplete:
            # TMDB has no more than this.
            self.notFound[movie.searchName()] = int(time.time())
        self.nextDownload()

    def downloadFailed(self, movie, failure):
        self.downloading = False
        print("[MovieJukebox] TMDB, '%s': %s" % (
            movie.searchName(), failure.getErrorMessage()))
        self.errors += 1
        if failure.check(tmdb.SaveError):
            self.wanted = []
            if self.isActive():
                self.failed(failure.getErrorMessage())
        elif self.errors >= MAX_ERRORS:
            self.wanted = []
            if self.isActive():
                self.session.open(
                    MessageBox,
                    _("TMDB can't be reached. Check the network of the receiver."),
                    MessageBox.TYPE_ERROR,
                    timeout=8)
        self.nextDownload()

    def filmCompleted(self, movie, found, replace=False):
        """Writes the .imdb file and shows the film with its new poster."""
        genres, text = found
        have = set(tag.lower() for tag in movie.tags)
        tags = movie.tags + \
            [genre for genre in genres if genre.lower() not in have]
        if replace or not movie.info or tags != movie.tags:
            written = movie.setImdb(
                tags, text if text and (
                    replace or not movie.info) else None)
        else:
            written = True
        movie.forgetIcon()
        if self.closing:
            return written
        chosen = self.scanner.tags[self.tag]
        self.scanner.collectTags()
        self.tag = self.scanner.tags.index(
            chosen) if chosen in self.scanner.tags else 0
        if self.working:
            return written
        self.showRail()
        if movie in self.view and movie.icon:
            cell = self.view.index(movie) - self.page * CELLS
            if 0 <= cell < CELLS:
                self.jobs.append(("cover%d" % cell, movie))
                self.coverTimer.start(1, True)
        if movie is self.current():
            self.showStage()
        return written

    def searchOnline(self):
        """INFO: the films that TMDB finds, to choose the right one."""
        movie = self.current()
        if not self.working and movie is not None and not movie.isUp:
            self.askOnline(movie, movie.searchName())

    def askOnline(self, movie, name):
        self.showDownload(_("SEARCHING..."))
        threads.deferToThread(
            tmdb.search, name, movie.isSeries).addCallbacks(
            lambda found: self.onlineFound(
                movie, name, found), lambda failure: self.onlineFound(
                movie, name, [], failure))

    def onlineFound(self, movie, name, found, failure=None):
        if self.closing:
            return
        self.showDownload()
        if failure is not None:
            print("[MovieJukebox] TMDB, '%s': %s" % (
                name, failure.getErrorMessage()))
        if not self.isActive():
            return
        choices = []
        for _score, result in found[:15]:
            kind = _("Film") if result.kind == "movie" else _("Series")
            title = tmdb.native(result.title)
            choices.append(
                ("%s (%s)  -  %s" %
                 (title,
                  tmdb.native(
                      result.year) or "?",
                     kind),
                    result))
        choices.append((_("Search another title..."), "title"))
        if installed("IMDb"):
            choices.append((_("Search IMDb"), "imdb"))
        text = _("TMDB can't be reached. Check the network of the receiver.") if failure is not None else _(
            "Which one is it?") if found else _("Nothing found.")
        self.session.openWithCallback(
            lambda choice=None: self.onlineChosen(
                movie, name, choice), ChoiceBox, title="%s  %s" %
            (text, name), list=choices)

    def onlineChosen(self, movie, name, choice):
        if not choice:
            return
        if choice[1] == "imdb":
            self.openImdb(movie)
        elif choice[1] == "title":
            from Screens.VirtualKeyBoard import VirtualKeyBoard
            self.session.openWithCallback(lambda text=None: text and self.askOnline(
                movie, text), VirtualKeyBoard, title=_("Search another title..."), text=name)
        else:
            self.showDownload(_("DOWNLOAD"))
            threads.deferToThread(
                tmdb.download, movie, choice[1], True).addCallbacks(
                lambda found: self.onlineSaved(
                    movie, found), self.onlineFailed)

    def onlineSaved(self, movie, found):
        self.notFound.pop(movie.searchName(), None)
        written = self.filmCompleted(movie, found, replace=True)
        if not self.closing:
            self.showDownload()
            if not written and self.isActive():
                self.failed(dirname(movie.filename))

    def onlineFailed(self, failure):
        print("[MovieJukebox] TMDB: %s" % failure.getErrorMessage())
        if self.closing:
            return
        self.showDownload()
        if self.isActive():
            if failure.check(tmdb.SaveError):
                self.failed(failure.getErrorMessage())
            else:
                self.session.open(
                    MessageBox,
                    _("TMDB can't be reached. Check the network of the receiver."),
                    MessageBox.TYPE_ERROR,
                    timeout=8)

    # Tags and IMDb.
    #
    def tagEditor(self):
        self.editTags(self.current())

    def editTags(self, movie, selection=0):
        """The tags of the collection, with a mark on the ones of the film."""
        tags = [tag for tag in self.scanner.tags if tag != allTags()]
        tags += [tag for tag in movie.tags if tag not in tags]
        choices = [(("[x]  " if tag in movie.tags else "[  ]  ") + tag, tag)
                   for tag in tags] + [(_("New tag..."), None)]
        self.session.openWithCallback(
            lambda choice=None: self.tagSwitched(
                movie, choices, choice), ChoiceBox, title="%s: %s" %
            (_("Tag Editor"), movie.searchName()), list=choices, selection=selection)

    def tagSwitched(self, movie, choices, choice):
        if not choice:  # EXIT: done.
            self.scan(select=movie.filename)
        elif choice[1] is None:
            from Screens.VirtualKeyBoard import VirtualKeyBoard
            self.session.openWithCallback(lambda text=None: self.tagTyped(
                movie, text), VirtualKeyBoard, title=_("New tag..."), text="")
        else:
            tags = [tag for tag in movie.tags if tag != choice[1]
                    ] if choice[1] in movie.tags else movie.tags + [choice[1]]
            self.saveTags(movie, tags)
            self.editTags(movie, choices.index(choice))

    def tagTyped(self, movie, text):
        new = splitTags(text or "")
        if new:
            self.saveTags(movie, movie.tags +
                          [tag for tag in new if tag not in movie.tags])
        self.editTags(movie)

    def saveTags(self, movie, tags):
        if not movie.setImdb(tags):
            self.failed(dirname(movie.filename))

    def searchImdb(self):
        movie = self.current()
        if self.working or movie is None or movie.isUp:
            return
        if not installed("IMDb"):
            self.session.open(
                MessageBox,
                _("The IMDb plugin is not installed."),
                MessageBox.TYPE_INFO,
                timeout=6)
        elif movie.info:
            self.session.openWithCallback(lambda answer: answer and self.openImdb(
                movie), MessageBox, _("There are already IMDb informations. Search again?"))
        else:
            self.openImdb(movie)

    def openImdb(self, movie):
        poster = []

        try:
            from Plugins.Extensions.IMDb.plugin import IMDB

            class JukeboxIMDB(IMDB):
                """The IMDb screen deletes its poster when it closes: its address is taken before."""

                def __init__(self, *args, **kwargs):
                    IMDB.__init__(self, *args, **kwargs)
                    self.skinName = "IMDB"

                def close(self, *args):
                    poster.append(getattr(self, "posterurl", None) or "")
                    IMDB.close(self, *args)
            self.session.openWithCallback(
                lambda data=None: self.imdbClosed(movie, data, poster[-1] if poster else ""),
                JukeboxIMDB,
                movie.searchName(),
                callbackNeeded=True)
        except Exception as err:
            print("[MovieJukebox] IMDb: %s" % err)
            self.session.open(
                MessageBox,
                _("The IMDb plugin of this image can't be used."),
                MessageBox.TYPE_ERROR,
                timeout=6)

    def imdbClosed(self, movie, data, poster=""):
        if isinstance(
                data, (list, tuple)) and len(data) > 1 and (
                data[0] or data[1]):
            self.session.openWithCallback(
                lambda answer: answer and self.imdbFound(movie, data, poster),
                MessageBox,
                _("Did you find the movie you searched for?"))

    def imdbFound(self, movie, data, poster=""):
        found = (splitTags(data[1] or ""), data[0] or "")
        if not self.filmCompleted(movie, found, replace=True):
            self.failed(dirname(movie.filename))
        elif poster:
            # 750 pixels high instead of the full size.
            url = str(poster).replace("_V1_", "_V1_QL75_UY750_")
            threads.deferToThread(
                tmdb.savePoster, url, movie.posterFile).addCallbacks(
                lambda done: self.filmCompleted(
                    movie, found, replace=True), self.posterFailed)

    @staticmethod
    def posterFailed(failure):
        print("[MovieJukebox] IMDb poster: %s" % failure.getErrorMessage())
