SUMMARY = "Lululla"
MAINTAINER = "Lululla"
SECTION = "base"
PRIORITY = "required"
LICENSE = "proprietary"

require conf/license/license-gplv2.inc

inherit gitpkgv allarch

SRCREV = "${AUTOREV}"
PV = "1.4+git${SRCPV}"
PKGV = "1.2+git${GITPKGV}"
PR = "r0"

SRC_URI = "git://github.com/Belfagor2005/jukebox.git;protocol=https;branch=main"

S = "${WORKDIR}/git"

FILES:${PN} = "${libdir}/enigma2/python/Plugins/Extensions/MovieJukebox"
do_install() {
    install -d ${D}${libdir}/enigma2/python/Plugins/Extensions/MovieJukebox
    cp -r ${S}/usr/lib/enigma2/python/Plugins/Extensions/MovieJukebox/* \
          ${D}${libdir}/enigma2/python/Plugins/Extensions/MovieJukebox/
}

