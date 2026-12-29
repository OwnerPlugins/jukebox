# -*- coding: utf-8 -*-
"""Skin of the jukebox: drawn for 1920x1080 and scaled here to the screen of the receiver, so it
does not depend on what the image can do.  Two sets of pictures: images/fhd and images/hd."""
from __future__ import absolute_import
from os.path import isfile, join

from enigma import addFont, getDesktop

from . import PLUGIN_PATH, _
from .settings import cfg

COLUMNS, ROWS = 7, 2
CELLS = COLUMNS * ROWS
LETTERS = 28
CREAM, SAND, SHADE = "#00FFF3D6", "#00D9C6A5", "#00A8957C"
INK, AMBER = "#00231510", "#00FFB02E"
FLAT, GLASS, RAIL = "#00140A10", "#00170C1E", "#002B2E35"
NEON = {
    "blue": "#003DA5FF",
    "orange": "#00FF7A1A",
    "magenta": "#00E040A0",
    "green": "#002ED3A5",
    "red": "#00FF4B5C",
    "gold": "#00E8B04A"}
KEYS = {
    "red": "#00E5484D",
    "green": "#0030A46C",
    "yellow": "#00F5C343",
    "blue": "#003E7BFA"}

desktop = getDesktop(0).size()
WIDTH, HEIGHT = desktop.width(), desktop.height()
KX, KY = WIDTH / 1920.0, HEIGHT / 1080.0
IMAGES = "fhd" if WIDTH >= 1920 else "hd"
# The pictures fit as they are on 1280x720 and 1920x1080; other screens
# stretch them.
SCALE = "" if (WIDTH, HEIGHT) in ((1920, 1080), (1280, 720)) else ' scale="1"'

FONTS = {
    "Regular": "MovieJukeboxRegular",
    "Semi": "MovieJukeboxSemi",
    "Bold": "MovieJukeboxBold"}


def registerFonts():
    """Inter, in the plugin; an image that can't add it uses its own font."""
    for name, fileName in (("Regular", "Inter-Regular.otf"),
                           ("Semi", "Inter-SemiBold.otf"), ("Bold", "Inter-Bold.otf")):
        path = join(PLUGIN_PATH, "fonts", fileName)
        alias = "MovieJukebox" + name
        try:
            if not isfile(path):
                raise IOError(path)
            try:
                addFont(path, alias, 100, False, 0)
            except TypeError:
                addFont(path, alias, 100, False)
            FONTS[name] = alias
        except Exception as err:
            print("[MovieJukebox] Font '%s' not added: %s" % (fileName, err))
            FONTS[name] = "Regular"


def X(value):
    return int(round(value * KX))


def Y(value):
    return int(round(value * KY))


def image(name):
    """'reel/reel_00' -> images/fhd/reel/reel_00.png"""
    return join(PLUGIN_PATH, "images", IMAGES, name + ".png")


def cabinet():
    """The cabinet with its neon, in the size of the screen (so it is not scaled)."""
    folder = "wqhd" if WIDTH >= 2560 else IMAGES
    return join(PLUGIN_PATH, "images", folder, "cabinet", "cabinet_%s.jpg" % cfg.neon.value)


def cellPosition(cell):
    """Top left corner of a cover with its plate."""
    return 150 + cell % COLUMNS * 232, 602 + cell // COLUMNS * 197


def box(x, y, w, h):
    return 'position="%d,%d" size="%d,%d"' % (X(x), Y(y), X(w), Y(h))


def picture(name, x, y, w, h, z):
    return '<widget name="%s" %s alphatest="blend"%s zPosition="%d" />' % (
        name, box(x, y, w, h), SCALE, z)


def label(name, x, y, w, h, font, size, colour, back, extra=""):
    return '<widget name="%s" %s font="%s;%d" foregroundColor="%s" backgroundColor="%s" transparent="1" %s zPosition="6" />' % (
        name, box(x, y, w, h), FONTS[font], max(10, int(round(size * KY))), colour, back, extra)


def hint(x, key, text):
    """A key hint at the foot of the cabinet; returns (skin, next x)."""
    skin = ""
    if key in KEYS:
        skin += '<eLabel %s backgroundColor="%s" zPosition="5" />' % (
            box(x, 1029, 16, 16), KEYS[key])
        x += 24
    else:
        width = 13 * len(key) + 14
        skin += '<eLabel text="%s" %s font="%s;%d" foregroundColor="%s" backgroundColor="%s" halign="center" valign="center" zPosition="5" />' % (
            key, box(x, 1021, width, 32), FONTS["Semi"], int(round(17 * KY)), INK, SAND)
        x += width + 8
    letters = len(text) if not isinstance(
        text, bytes) else len(
        text.decode(
            "utf-8", "ignore"))
    width = 11 * letters + 8
    skin += '<eLabel text="%s" %s font="%s;%d" foregroundColor="%s" backgroundColor="#00120406" transparent="1" valign="center" noWrap="1" zPosition="5" />' % (
        text.replace("&", "&amp;"), box(x, 1017, width, 40), FONTS["Regular"], int(round(18 * KY)), SAND)
    return skin, x + width + 12


def buildSkin():
    registerFonts()
    neon = NEON[cfg.neon.value]
    line, middle, right = 'noWrap="1"', 'halign="center" valign="center" noWrap="1"', 'halign="right" valign="center" noWrap="1"'
    parts = [
        '<screen name="MovieJukebox" position="0,0" size="%d,%d" flags="wfNoBorder" backgroundColor="#0008060C" title="Movie Jukebox">' % (WIDTH, HEIGHT),
        # Cabinet and neon are one opaque picture: nothing big to blend on every redraw.
        '<ePixmap pixmap="%s" %s alphatest="off" scale="1" zPosition="0" />' % (cabinet(), box(0, 0, 1920, 1080)),
        picture("bubblesLeft", 49, 450, 38, 544, 2),
        picture("bubblesRight", 1833, 450, 38, 544, 2),
        picture("reel", 658, 208, 246, 330, 2),
        picture("marquee", 330, 208, 330, 330, 3),
        picture("stageFilm", 354, 267, 282, 212, 4),
        picture("cover", 354, 232, 282, 282, 5),
        label("stageText", 372, 300, 246, 146, "Bold", 27, CREAM, FLAT, 'halign="center" valign="center"'),
        label("kind", 934, 214, 480, 28, "Semi", 20, neon, GLASS, line),
        label("title", 934, 243, 742, 50, "Bold", 36, CREAM, GLASS, line),
        label("tags", 934, 302, 494, 32, "Semi", 22, SAND, GLASS, line),
        label("info", 934, 340, 494, 140, "Regular", 20, SAND, GLASS),
        label("facts", 934, 494, 494, 30, "Regular", 19, SHADE, GLASS, line),
        label("tagCaption", 1460, 310, 216, 24, "Semi", 15, "#00B06A2C", "#00120806", middle),
        label("tag", 1460, 336, 216, 40, "Bold", 25, AMBER, "#00120806", middle),
        label("tagCount", 1460, 378, 216, 26, "Semi", 15, "#00B06A2C", "#00120806", middle),
        label("codeCaption", 1460, 440, 216, 24, "Semi", 15, "#00B06A2C", "#00120806", middle),
        label("code", 1460, 462, 216, 66, "Bold", 52, AMBER, "#00120806", middle),
        picture("tagFocus", 1444, 294, 248, 124, 5),
        picture("letterKey", 160, 556, 46, 38, 4),
        label("status", 1470, 558, 176, 34, "Regular", 19, SAND, RAIL, right),
        '<widget source="global.CurrentTime" render="Label" %s font="%s;%d" foregroundColor="%s" backgroundColor="%s" transparent="1" halign="right" valign="center" zPosition="6"><convert type="ClockToText">Default</convert></widget>' % (
            box(1656, 558, 104, 34), FONTS["Semi"], int(round(23 * KY)), CREAM, RAIL),
        label("empty", 260, 604, 1400, 158, "Semi", 30, CREAM, FLAT, 'halign="center" valign="center"'),
        picture("ring", 150, 600, 232, 199, 5)]
    for index in range(LETTERS):
        parts.append(
            label(
                "letter%d" %
                index,
                160 +
                index *
                46,
                556,
                46,
                38,
                "Semi",
                21,
                CREAM,
                RAIL,
                middle))
    for cell in range(CELLS):
        x, y = cellPosition(cell)
        parts += [
            picture(
                "film%d" %
                cell,
                x +
                13,
                y +
                4,
                206,
                154,
                2),
            picture(
                "cover%d" %
                cell,
                x +
                13,
                y +
                4,
                206,
                154,
                3),
            label(
                "text%d" %
                cell,
                x +
                23,
                y +
                26,
                186,
                110,
                "Semi",
                19,
                CREAM,
                FLAT,
                'halign="center" valign="center"'),
            picture(
                "strip%d" %
                cell,
                x +
                7,
                y +
                161,
                218,
                32,
                3),
            label(
                "code%d" %
                cell,
                x +
                7,
                y +
                161,
                48,
                30,
                "Bold",
                17,
                CREAM,
                "#00C8202F",
                middle),
            label(
                "name%d" %
                cell,
                x +
                61,
                y +
                161,
                160,
                30,
                "Semi",
                16,
                INK,
                "#00FBF2DC",
                'valign="center" noWrap="1"')]
    x = 166
    for key, text in (("OK", _("watch")), ("red", _("delete")), ("green", _("list")), ("yellow", _("sort")), ("blue", _("genre")),
                      ("CH+-", _("genre")), ("0-9", _("code") if cfg.numbers.value == "code" else _("letter")),
                      ("INFO", _("poster")), ("MENU", _("options")), ("EXIT", _("close"))):
        skin, x = hint(x, key, text)
        parts.append(skin)
    parts.append("</screen>")
    return "\n".join(parts)
