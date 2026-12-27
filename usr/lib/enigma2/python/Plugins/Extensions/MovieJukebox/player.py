# -*- coding: utf-8 -*-
"""The film player of the image, with a list of films for series and films in parts."""
from __future__ import absolute_import
from os.path import basename

from Components.ActionMap import ActionMap
from enigma import eServiceReference
from Screens.ChoiceBox import ChoiceBox
from Screens.InfoBar import MoviePlayer
from Screens.MessageBox import MessageBox

from . import _


def movieRef(path):
    """Recordings (.ts) are played by enigma2's own player, the rest by GStreamer (4097)."""
    return eServiceReference(
        1 if path.lower().endswith(".ts") else 4097, 0, path)


class JukeboxPlayer(MoviePlayer):
    def __init__(self, session, playlist):
        self.playlist = playlist
        self.current = 0
        MoviePlayer.__init__(self, session, movieRef(playlist[0]))
        self.skinName = "MoviePlayer"
        self["extended_actions"] = ActionMap(["MovieJukeboxActions"], {
            "channelUp": self.nextEntry,
            "channelDown": self.previousEntry}, -1)

    def leavePlayer(self):
        self.session.openWithCallback(
            self.leaveConfirmed,
            MessageBox,
            _("Stop playing this movie?"))

    def leaveConfirmed(self, answer):
        if answer:
            self.close()

    def doEofInternal(self, playing):
        if not self.execing or not playing:
            return
        if self.current + 1 < len(self.playlist):
            self.nextEntry()
        else:
            self.close()  # The end: back to the jukebox.

    def showMovies(self, *args):
        if len(self.playlist) > 1:
            entries = [(basename(path), index)
                       for index, path in enumerate(self.playlist)]
            self.session.openWithCallback(
                self.entryChosen,
                ChoiceBox,
                title=_("Select..."),
                list=entries,
                selection=self.current)

    def entryChosen(self, choice=None):
        if choice:
            self.play(choice[1])

    def play(self, index):
        self.current = index
        self.session.nav.playService(movieRef(self.playlist[index]))

    def previousEntry(self):
        if self.current > 0:
            self.play(self.current - 1)

    def nextEntry(self):
        if self.current + 1 < len(self.playlist):
            self.play(self.current + 1)
