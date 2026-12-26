#!/bin/bash
# Copyright (c) 2026 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
set -e
cd "$(dirname "$0")/.."
make -s
rm -rf build/iso && mkdir -p build/iso/boot/grub
cp build/kernel.elf build/iso/boot/
cp boot/grub.cfg build/iso/boot/grub/
grub-mkrescue -o build/openAveryOS-kernel.iso build/iso >/dev/null 2>&1
ls -l build/openAveryOS-kernel.iso
