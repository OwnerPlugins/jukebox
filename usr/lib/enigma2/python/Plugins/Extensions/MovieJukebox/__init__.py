# -*- coding: utf-8 -*-
# Movie Jukebox by AliAbdul
import gettext
import os

from Components.Language import language
from Tools.Directories import resolveFilename, SCOPE_PLUGINS

__version__ = "1.3"

PluginLanguageDomain = "MovieJukebox"
PluginLanguagePath = "Extensions/MovieJukebox/locale"
PLUGIN_PATH = os.path.dirname(os.path.abspath(__file__))
isDreamOS = os.path.exists("/var/lib/dpkg/status")


def localeInit():
    if isDreamOS:
        # getLanguage returns e.g. "fi_FI"; Enigma does not set this there and
        # gettext needs it.
        os.environ["LANGUAGE"] = language.getLanguage()[:2]
    gettext.bindtextdomain(
        PluginLanguageDomain,
        resolveFilename(
            SCOPE_PLUGINS,
            PluginLanguagePath))


def _(txt):
    """The plugin's own catalogue first, then the one of enigma2."""
    if not txt:
        return ""
    translated = gettext.dgettext(PluginLanguageDomain, txt)
    return translated if translated != txt else gettext.gettext(txt)


localeInit()
language.addCallback(localeInit)
