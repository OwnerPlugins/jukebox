#!/bin/sh
# MovieJukebox installer: wget -q "https://raw.githubusercontent.com/Belfagor2005/jukebox/main/installer.sh" -O - | /bin/sh

version='1.3'
changelog='Fixed flickering on OpenPLi: opaque backgrounds already in the right size'

TMPPATH=/tmp/MovieJukebox-install
FILEPATH=/tmp/MovieJukebox-main.tar.gz
URL='https://github.com/Belfagor2005/jukebox/archive/refs/heads/main.tar.gz'

echo "Starting MovieJukebox installation..."

if [ ! -d /usr/lib64 ]; then
    PLUGINPATH=/usr/lib/enigma2/python/Plugins/Extensions/MovieJukebox
else
    PLUGINPATH=/usr/lib64/enigma2/python/Plugins/Extensions/MovieJukebox
fi

cleanup() {
    [ -d "$TMPPATH" ] && rm -rf "$TMPPATH"
    [ -f "$FILEPATH" ] && rm -f "$FILEPATH"
}

detect_os() {
    if [ -f /var/lib/dpkg/status ]; then
        OSTYPE="DreamOs"
        STATUS="/var/lib/dpkg/status"
    elif [ -f /etc/opkg/opkg.conf ] || [ -f /var/lib/opkg/status ]; then
        OSTYPE="OE"
        STATUS="/var/lib/opkg/status"
    else
        OSTYPE="Unknown"
        STATUS=""
    fi
    echo "Detected OS type: $OSTYPE"
}

UPDATED=0
pkg_update() {
    [ "$UPDATED" = 1 ] && return 0
    UPDATED=1
    case "$OSTYPE" in
        DreamOs) apt-get update >/dev/null 2>&1 ;;
        OE) opkg update >/dev/null 2>&1 ;;
    esac
}

install_pkg() {
    pkg=$1
    if [ -n "$STATUS" ] && grep -qs "^Package: $pkg\$" "$STATUS"; then
        echo "$pkg already installed"
        return 0
    fi
    echo "Installing $pkg..."
    pkg_update
    case "$OSTYPE" in
        DreamOs) apt-get install -y "$pkg" >/dev/null 2>&1 ;;
        OE) opkg install "$pkg" >/dev/null 2>&1 ;;
        *) false ;;
    esac || echo "Could not install $pkg, continuing anyway..."
}

detect_os
cleanup
mkdir -p "$TMPPATH"

command -v wget >/dev/null 2>&1 || install_pkg wget
if ! command -v wget >/dev/null 2>&1; then
    echo "wget is missing and could not be installed."
    exit 1
fi

# root certificates: downloads are now verified
install_pkg ca-certificates

echo "Downloading MovieJukebox..."
if ! wget -q "$URL" -O "$FILEPATH"; then
    echo "Failed to download MovieJukebox package!"
    echo "If this is a certificate error: opkg install ca-certificates (or check date/time of the box)"
    cleanup
    exit 1
fi

echo "Extracting package..."
if ! tar -xzf "$FILEPATH" -C "$TMPPATH"; then
    echo "Failed to extract MovieJukebox package!"
    cleanup
    exit 1
fi

SRC=""
for d in "$TMPPATH/jukebox-main/usr/lib/enigma2/python/Plugins/Extensions/MovieJukebox" \
         "$TMPPATH/jukebox-main/usr/lib64/enigma2/python/Plugins/Extensions/MovieJukebox"; do
    [ -d "$d" ] && { SRC="$d"; break; }
done
if [ -z "$SRC" ]; then
    echo "Could not find plugin files in extracted archive"
    find "$TMPPATH" -type d | head -10
    cleanup
    exit 1
fi

# Never replace a working plugin with an incomplete archive
MISSING=""
for f in plugin.py __init__.py jukebox.py movies.py player.py settings.py skin.py tmdb.py keymap.xml \
         images/fhd/cabinet/cabinet_red.jpg images/hd/cabinet/cabinet_red.jpg; do
    [ -f "$SRC/$f" ] || MISSING="$MISSING $f"
done
if [ -n "$MISSING" ]; then
    echo "Downloaded archive is incomplete, missing:$MISSING"
    echo "Installation aborted, the installed version was not changed."
    cleanup
    exit 1
fi

echo "Installing plugin files..."
# Pictures of the old versions had other names: no settings or films are in this folder
rm -rf "$PLUGINPATH"
mkdir -p "$PLUGINPATH"
cp -r "$SRC"/* "$PLUGINPATH/"
# Repository tools: not needed on the box
rm -f "$PLUGINPATH/update_translations.py"
find "$PLUGINPATH/locale" -name "*.po*" -exec rm -f {} \; 2>/dev/null
sync

if [ -z "$(ls -A "$PLUGINPATH" 2>/dev/null)" ]; then
    echo "Plugin installation failed or directory is empty!"
    cleanup
    exit 1
fi

cleanup
sync

box_type=$(sed -n '1p' /etc/hostname 2>/dev/null)
distro_value="Unknown"
distro_version="Unknown"
if [ -r /etc/os-release ]; then
    distro_value=$(grep '^NAME=' /etc/os-release 2>/dev/null | cut -d'"' -f2)
    distro_version=$(grep '^VERSION_ID=' /etc/os-release 2>/dev/null | cut -d'"' -f2)
elif [ -r /etc/issue ]; then
    distro_value=$(head -n 1 /etc/issue 2>/dev/null | awk '{print $1}')
    distro_version=$(head -n 1 /etc/issue 2>/dev/null | awk '{print $2}')
fi
python_vers=$( (python3 --version || python --version) 2>&1 | head -n1)

cat <<EOF

#########################################################
#      MovieJukebox $version INSTALLED SUCCESSFULLY          #
#                developed by LULULLA                   #
#               https://corvoboys.org                   #
#########################################################
#        Restart the GUI to load the new version        #
#########################################################
^^^^^^^^^^Debug information:
BOX MODEL: ${box_type:-Unknown}
OS SYSTEM: $OSTYPE
PYTHON: $python_vers
IMAGE NAME: ${distro_value:-Unknown}
IMAGE VERSION: ${distro_version:-Unknown}
PLUGIN PATH: $PLUGINPATH
PLUGIN VERSION: $version
EOF
printf 'CHANGELOG: %b\n' "$changelog"

exit 0
