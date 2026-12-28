<h1 align="center">🎬 Movie Jukebox for Enigma2</h1>

<p align="center">
  <a href="https://github.com/Belfagor2005/jukebox"><img src="https://img.shields.io/badge/Version-1.2-blue.svg" alt="Version 1.2"></a>
  <a href="https://www.gnu.org/licenses/gpl-3.0.html"><img src="https://img.shields.io/badge/License-GPLv3-blue.svg" alt="GPLv3"></a>
  <a href="https://python.org"><img src="https://img.shields.io/badge/Python-3.x-yellow.svg" alt="Python 3"></a>
  <a href="https://github.com/Belfagor2005/jukebox/actions/workflows/pylint.yml"><img src="https://github.com/Belfagor2005/jukebox/actions/workflows/pylint.yml/badge.svg" alt="pylint"></a>
</p>

<p align="center">
  <a href="https://ko-fi.com/lululla"><img src="https://img.shields.io/badge/_-Ko--fi-red.svg?logo=kofi&labelColor=555555&style=for-the-badge" alt="Ko-fi"></a>
  <a href="https://paypal.me/belfagor2005"><img src="https://img.shields.io/badge/_-PayPal-green.svg?logo=paypal&labelColor=555555&style=for-the-badge" alt="PayPal"></a>
</p>

<p align="center"><img src="screen/jukebox.png" width="860" alt="Movie Jukebox"></p>

Your films in a neon jukebox: covers in the windows of the cabinet, a turning reel, running
bulbs and a code for every film.

---

## Features

- Films by letter and by genre (tags)
- Film codes: type the number and the film starts
- Series and films in parts (`cd1`, `cd2`...) played one after the other
- Plot and tags saved next to the film, in a `.imdb` file
- Neon in six colours; the moving parts can be turned off
- Pictures for 1920x1080 and 1280x720

## Installation

```
wget -q "https://raw.githubusercontent.com/Belfagor2005/jukebox/main/installer.sh" -O - | /bin/sh
```

or copy the ipk to `/tmp` and run
`opkg install /tmp/enigma2-plugin-extensions-moviejukebox_1.2_all.ipk`. Then restart the GUI.

Optional plugins, used only when installed: IMDb, DVDPlayer, CutListEditor, DVDBurn.

## Keys

| Key | Action |
|-----|--------|
| OK | watch / open the folder |
| Arrows | choose; UP from the first row: letters, then genres |
| CH+ / CH- | genre |
| 0-9 | film code (or letter: see MENU) |
| 🔴 RED | delete, after a confirmation |
| 🟢 GREEN | list of the films |
| 🟡 YELLOW | sort |
| 🔵 BLUE | choose the genre |
| INFO | poster and plot from TMDB (or IMDb) |
| MENU | options |
| EXIT | up one folder / close |

## Posters and plots

The first time films without a poster or a plot are found, the plugin asks whether to download
them from TMDB; then it does it by itself (MENU: Automatic download). They are saved in the
folder of the film, so they are downloaded only once:

- `film.jpg` next to `film.mkv`, `poster.jpg` in a folder or a DVD
- genres and plot in `film.mkv.imdb`

A poster is downloaded by itself only when the title is close enough. For the others press
**INFO** and choose the right film, or type another title.

The automatic download never replaces your own pictures. The first one found is shown:
`film.jpg`, `film.mkv.png` / `.jpg`, `film.png`, `film-poster.jpg`; in a folder or a DVD
`poster`, `cover`, `folder` or `movie`.

To use a TMDB key of your own write it in `/etc/enigma2/moviejukebox_tmdb.key`.

## Translations

`update_translations.py` in the plugin folder, or the **Update Translations** workflow.

## Credits

- Original Movie Jukebox by **AliAbdul**
- Development by **Lululla**
- Font: Inter, SIL Open Font License
- This product uses the TMDB API but is not endorsed or certified by TMDB.
