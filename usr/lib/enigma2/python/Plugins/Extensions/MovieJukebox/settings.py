# -*- coding: utf-8 -*-
from Components.config import config, ConfigLocations, ConfigSelection, ConfigSubsection, ConfigYesNo

from . import _

SORTS = ["name_asc", "name_desc", "date_asc", "date_desc"]
NEON = [("blue", _("Blue")), ("magenta", _("Magenta")), ("red", _("Red")),
        ("orange", _("Orange")), ("gold", _("Gold")), ("green", _("Green"))]

config.plugins.MovieJukebox = ConfigSubsection()
cfg = config.plugins.MovieJukebox
cfg.sort = ConfigSelection(choices=SORTS, default="name_asc")
cfg.bookmarks = ConfigSelection(
    choices=[
        "all",
        "selected",
        "user"],
    default="all")
cfg.locations = ConfigLocations(default=["/media/hdd/movie/"])
cfg.show_extralabel = ConfigYesNo(default=True)
cfg.show_subdirs = ConfigYesNo(default=True)
# Posters and details from TMDB for the films without: asked the first time.
cfg.online = ConfigSelection(choices=["ask", "yes", "no"], default="ask")
cfg.neon = ConfigSelection(choices=NEON, default="blue")
cfg.animation = ConfigYesNo(default=True)
# Number keys: the code of a film, as on a jukebox, or the letters as on a
# phone.
cfg.numbers = ConfigSelection(
    choices=[("code", _("film code")), ("letter", _("letter"))], default="code")
