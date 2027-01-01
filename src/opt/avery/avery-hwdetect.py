#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""硬件画像：输出统一 JSON，供 avery-adapt / 能力矩阵使用。"""
import json, os, platform, shutil, subprocess

OUT_DIRS = ['/run/avery', os.path.expanduser('~/.cache/avery')]


def run(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True,
                              timeout=6).stdout.strip()
    except Exception:
        return ''


def vm_env():
    dm = (run('cat /sys/class/dmi/id/sys_vendor /sys/class/dmi/id/product_name') or '').lower()
    for k in ('qemu', 'kvm', 'virtualbox', 'vmware', 'hyper-v', 'bochs', 'digitalocean'):
        if k in dm:
            return True, k
    # 旧版要求 /proc/acpi 存在才看 hypervisor 标志，容器/精简内核里这目录都没有，
    # 于是虚拟机被当成真机、套用真机档（v106 修）
    if 'hypervisor' in (run('grep -m1 flags /proc/cpuinfo') or ''):
        return True, 'hypervisor-flag'
    return False, ''


def gpu():
    names = run("lspci 2>/dev/null | grep -Ei 'vga|3d|display'").strip()
    if not names:
        names = run("ls /sys/class/drm 2>/dev/null | grep -E '^card[0-9]$' | head -3")
    paravirt = any(k in names.lower() for k in ('virtio', 'qxl', 'vmware'))
    return names or 'unknown', paravirt


ARCH_MAP = {
    'x86_64': ('x86_64', 'amd64'), 'amd64': ('x86_64', 'amd64'),
    'aarch64': ('aarch64', 'arm64'), 'arm64': ('aarch64', 'arm64'),
    'i386': ('x86', 'i386'), 'i686': ('x86', 'i386'),
    'armv7l': ('armhf', 'armhf'),
}


def main():
    is_vm, why = vm_env()
    gp, paravirt = gpu()
    mem = 0
    try:
        mem = int(run("awk '/MemTotal/{print $2}' /proc/meminfo") or 0) // 1024
    except Exception:
        pass
    disp = run('xrandr --current 2>/dev/null | grep -m1 " current "')
    arch = (platform.machine() or '').lower()
    an, ad = ARCH_MAP.get(arch, (arch, arch))
    data = {
        'arch': arch,
        'arch_norm': an,
        'arch_deb': ad,
        'arch_supported': an in ('x86_64', 'aarch64'),
        'vm': is_vm, 'vm_reason': why,
        'gpu': gp, 'gpu_paravirt': paravirt,
        'cpu': (run('lscpu | grep -m1 "Model name"').split(':', 1)[-1].strip() or 'unknown'),
        'cores': os.cpu_count() or 1,
        'mem_mb': mem,
        'display': disp or 'unknown',
        'net': run("ls /sys/class/net | grep -v lo | tr '\\n' ' '"),
        'battery': shutil.which('upower') and bool(run('upower -e | grep -m1 battery')),
        'wine': bool(shutil.which('wine')),
    }
    txt = json.dumps(data, ensure_ascii=False, indent=2)
    for d in OUT_DIRS:
        try:
            os.makedirs(d, exist_ok=True)
            open(os.path.join(d, 'hw.json'), 'w').write(txt)
        except Exception:
            pass
    print(txt)


if __name__ == '__main__':
    main()
