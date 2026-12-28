#!/bin/sh
set -eu
mkdir /out
cp /boot/vmlinuz-*-cloud-amd64 /out/kernel
dpkg-query -W -f='${source:Package} ${source:Version}\n' 'linux-image-*-cloud-amd64' > /out/kernel-source.txt
cd /rootfs
chmod -R a+rX opt/vision
chmod 755 init opt/vision/desktop opt/vision/panel
echo 'vision:x:1000:1000:VISION:/home/vision:/bin/sh' >> etc/passwd
echo 'vision:x:1000:' >> etc/group
mkdir -p home/vision/.config/openbox dev proc sys run tmp
cat > home/vision/.config/openbox/menu.xml <<'XML'
<openbox_menu xmlns="http://openbox.org/3.4/menu">
  <menu id="root-menu" label="VISION">
    <item label="Text editor"><action name="Execute"><execute>mousepad</execute></action></item>
    <item label="Calculator"><action name="Execute"><execute>galculator</execute></action></item>
    <item label="Files"><action name="Execute"><execute>pcmanfm</execute></action></item>
    <item label="Terminal"><action name="Execute"><execute>xterm</execute></action></item>
  </menu>
</openbox_menu>
XML
chown -R 1000:1000 home/vision
rm -rf usr/share/man usr/share/locale usr/share/zoneinfo usr/share/help usr/share/info \
    usr/lib/python3/dist-packages/pip* usr/share/python-wheels opt/runtime/lib/python*/site-packages/pip* \
    usr/lib/x86_64-linux-gnu/dri usr/lib/x86_64-linux-gnu/libLLVM* usr/lib/x86_64-linux-gnu/libz3* \
    var/cache/apt var/lib/apt var/log/* etc/machine-id var/lib/dbus/machine-id opt/vision/computer_controller/tests
# Include package attribution and record exact Debian source versions for redistribution.
dpkg-query --admindir=/rootfs/var/lib/dpkg -W -f='${source:Package} ${source:Version}\n' |sort -u > /out/debian-sources.txt
find . -print0 | LC_ALL=C sort -z | cpio --null -o -H newc | zstd -T2 -4 -o /out/desktop.zst
