# -*- coding: utf-8 -*-
# Movie Jukebox by AliAbdul
from Plugins.Plugin import PluginDescriptor

from . import _


def start(session, **kwargs):
    from .jukebox import MovieJukebox
    session.open(MovieJukebox)


def Plugins(**kwargs):
    return PluginDescriptor(
        name=_("Movie Jukebox"),
        description=_("Your films in a neon jukebox"),
        where=[
            PluginDescriptor.WHERE_EXTENSIONSMENU,
            PluginDescriptor.WHERE_PLUGINMENU],
        fnc=start,
        icon="plugin.png")
