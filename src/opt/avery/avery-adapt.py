#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""按硬件画像自动适配：虚拟机走"省电省帧"档，真机走"硬件合成"档。可回滚。"""
import json, os, shlex, shutil, subprocess, sys, time

LOG = '/var/log/avery/adapt.log'
# /usr/share/avery 是 root 的目录，普通用户跑 adapt 根本写不进去（实测写出失败），
# 于是能力清单永远不存在。主路径改到用户可写位置，系统路径只做尽力副本（v106 修）
CAPS = os.path.expanduser('~/.config/avery/capabilities.json')
CAPS_SYS = '/usr/share/avery/capabilities.json'
PROFILE_VM = {
    'xfwm4/general/use_compositing': 'false',
    'xfwm4/general/show_frame_shadow': 'false',
    'xfwm4/general/show_popup_shadow': 'false',
    'xfwm4/general/vblank_mode': 'off',
}
PROFILE_HW = {
    'xfwm4/general/use_compositing': 'true',
    'xfwm4/general/show_frame_shadow': 'true',
    'xfwm4/general/show_popup_shadow': 'true',
    'xfwm4/general/vblank_mode': 'glx',
}


def sh(cmd):
    try:
        return subprocess.run(cmd, shell=True, capture_output=True, text=True, timeout=10)
    except Exception:
        return None


def log(msg):
    try:
        os.makedirs(os.path.dirname(LOG), exist_ok=True)
        with open(LOG, 'a') as f:
            f.write('%s %s\n' % (time.strftime('%F %T'), msg))
    except Exception:
        pass


def hw():
    for p in ('/run/avery/hw.json', os.path.expanduser('~/.cache/avery/hw.json')):
        if os.path.exists(p):
            try:
                return json.load(open(p))
            except Exception:
                pass
    out = sh('avery-hwdetect').stdout if shutil.which('avery-hwdetect') else ''
    try:
        return json.loads(out)
    except Exception:
        # 兜底不能写死"真机"：探测失败时按虚拟机档走（更保守，不会把合成开着）
        import platform
        try:
            flags = open('/proc/cpuinfo').read()
            is_vm = 'hypervisor' in flags
        except Exception:
            is_vm = True
        try:
            mem = (os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')) // (1024 * 1024)
        except Exception:
            mem = 4096
        return {'arch': platform.machine(), 'vm': is_vm, 'mem_mb': mem,
                'gpu_paravirt': False}


WALL_HD = '/usr/share/backgrounds/avery-wallpaper.png'
WALL_SD = '/usr/share/backgrounds/avery-wallpaper-720.jpg'


def set_wallpaper(path):
    # 路径直接拼进 shell：名字里带空格/引号就失效（v106 修，改用 shlex.quote）
    q = shlex.quote(path)
    sh('for k in $(xfconf-query -c xfce4-desktop -l 2>/dev/null | grep -E "last-image$"); do '
       'xfconf-query -c xfce4-desktop -p "$k" -s %s >/dev/null 2>&1; done' % q)
    log('wallpaper -> %s' % path)


def set_perf(mode):
    try:
        d = os.path.expanduser('~/.config/avery')
        os.makedirs(d, exist_ok=True)
        with open(os.path.join(d, 'perf'), 'w') as f:
            f.write(mode)
        log('perf mode=%s' % mode)
    except Exception:
        pass


def set_zram(on):
    if shutil.which('avery-zram'):
        sh('avery-zram %s' % ('on' if on else 'off'))
        log('zram %s' % ('on' if on else 'off'))


def apply_profile(prof, tag):
    """属性已存在时用 -n 会报 "already exists"，于是整条设置静默失败。
    先按"直接改"，不行再按"新建"两种类型兜（v106 修）"""
    for k, v in prof.items():
        q = shlex.quote(str(v))
        ok = False
        for extra in ('-s %s' % q, '-n -t bool -s %s' % q, '-n -t string -s %s' % q):
            r = sh('xfconf-query -c xfwm4 -p /%s %s' % (k, extra))
            if r is not None and r.returncode == 0:
                ok = True
                break
        # 改完核对一遍，别记"已设置"其实没动
        got = sh('xfconf-query -c xfwm4 -p /%s' % k)
        real = (got.stdout.strip().splitlines()[-1] if got and got.stdout.strip() else '')
        log('set %s=%s (%s) ok=%s real=%s' % (k, v, tag, ok, real))


def write_caps(h, tag):
    caps = {
        'arch': h.get('arch'), 'env': 'vm' if h.get('vm') else 'bare', 'profile': tag,
        'mem_mb': h.get('mem_mb'),
        'features': {
            'wine_exe': {'state': 'ok' if h.get('wine') and not h.get('vm') else 'limited',
                         'reason': '虚拟机内无 3D 且 rpcss 受限，建议真机使用'},
            'waydroid_apk': {'state': 'ok' if not h.get('vm') else 'limited',
                             'reason': '需要内核 binder，虚拟机内可能不可用'},
            'compositing': {'state': 'on' if tag == 'hw' else 'off',
                            'reason': '虚拟机软件渲染，关闭合成以保帧率'},
            'dynamic_wallpaper': {'state': 'on' if tag == 'hw' else 'off',
                                  'reason': '内存/GPU 不足时降低壁纸开销'},
        },
    }
    ok = False
    for target in (CAPS, CAPS_SYS):
        try:
            os.makedirs(os.path.dirname(target), exist_ok=True)
            tmp = target + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as f:
                json.dump(caps, f, ensure_ascii=False, indent=2)
            os.replace(tmp, target)
            ok = ok or (target == CAPS)
        except Exception as e:
            log('caps write failed (%s): %s' % (target, e))
    # 以前不管写没写成都记"written"，排查时会被误导（v106 修）
    log('caps %s: %s profile=%s' % ('written' if ok else 'NOT written', CAPS, tag))
    return ok


def main():
    cmd = sys.argv[1] if len(sys.argv) > 1 else 'apply'
    h = hw()
    if cmd == 'status':
        print(json.dumps(h, ensure_ascii=False, indent=2))
        if os.path.exists(CAPS):
            print(open(CAPS).read())
        return
    if cmd == 'rollback':
        apply_profile(PROFILE_HW, 'rollback')
        print('已回滚到硬件合成档')
        return
    tag = 'vm' if h.get('vm') else 'hw'
    apply_profile(PROFILE_VM if tag == 'vm' else PROFILE_HW, tag)
    if tag == 'vm':
        set_wallpaper(WALL_SD if os.path.exists(WALL_SD) else WALL_HD)
        set_perf('low')
        if (h.get('mem_mb') or 0) < 5120:
            set_zram(True)
    else:
        set_wallpaper(WALL_HD)
        set_perf('high')
        set_zram(False)
        # 半虚拟化显卡（virtio-gpu/virgl）：明确走硬件合成路径
        if h.get('gpu_paravirt'):
            try:
                os.makedirs('/etc/environment.d', exist_ok=True)
                open('/etc/environment.d/avery-gpu.conf', 'w').write(
                    'MESA_LOADER_DRIVER_OVERRIDE=virpipe\nLIBGL_ALWAYS_SOFTWARE=0\n')
                log('virgl hint written (paravirt gpu)')
            except Exception:
                pass
    write_caps(h, tag)
    print('适配完成：%s 档（vm=%s, arch=%s）' % (tag, h.get('vm'), h.get('arch')))


if __name__ == '__main__':
    main()
