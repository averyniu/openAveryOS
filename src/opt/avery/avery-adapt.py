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
# Xfwm4 4.14+ 用 /general/vsync（枚举 glx|xrender|no）。
# 旧版写 /general/vblank_mode 是已废弃键：写了也不生效，虚拟机里 vsync 仍开着，掉帧照旧。
PROFILE_VM = {
    'xfwm4/general/use_compositing': 'false',
    'xfwm4/general/show_frame_shadow': 'false',
    'xfwm4/general/show_popup_shadow': 'false',
    'xfwm4/general/vsync': 'no',
}
PROFILE_HW = {
    'xfwm4/general/use_compositing': 'true',
    'xfwm4/general/show_frame_shadow': 'true',
    'xfwm4/general/show_popup_shadow': 'true',
    'xfwm4/general/vsync': 'glx',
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
    # 自研桌面层读取这个“档位默认壁纸”；用户自定义壁纸另存，绝不在登录时覆盖。
    try:
        target = os.path.expanduser('~/.config/avery/profile-wallpaper')
        os.makedirs(os.path.dirname(target), exist_ok=True)
        with open(target + '.tmp', 'w', encoding='utf-8') as f:
            f.write(path + '\n')
        os.replace(target + '.tmp', target)
    except Exception as e:
        log('profile wallpaper write failed: %s' % e)
    # 兼容 XFCE 工具；路径用 shlex.quote，不做额外 shell 展开。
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
        # avery-zram 接受 on/off；旧版把 on/off 当容量 MB，算术解析直接失败。
        r = sh('avery-zram %s' % ('on 2048' if on else 'off'))
        ok = bool(r is not None and r.returncode == 0)
        log('zram %s: %s' % ('on' if on else 'off', 'ok' if ok else 'FAILED'))
        return ok
    log('zram: command missing')
    return False


def apply_profile(prof, tag):
    """属性已存在时用 -n 会报 "already exists"，于是整条设置静默失败。
    先按"直接改"，不行再按"新建"两种类型兜（v106 修）"""
    for k, v in prof.items():
        typ = 'string' if k.endswith('vsync') else 'bool'
        q = shlex.quote(str(v))
        ok = False
        for extra in ('-s %s' % q, '-n -t %s -s %s' % (typ, q)):
            r = sh('xfconf-query -c xfwm4 -p /%s %s' % (k, extra))
            if r is not None and r.returncode == 0:
                ok = True
                break
        # 改完核对一遍，别记"已设置"其实没动
        got = sh('xfconf-query -c xfwm4 -p /%s' % k)
        real = (got.stdout.strip().splitlines()[-1] if got and got.stdout.strip() else '')
        if not ok or real.strip().lower() != str(v).lower():
            log('set %s=%s (%s) MISMATCH ok=%s real=%s' % (k, v, tag, ok, real))
        else:
            log('set %s=%s (%s) ok=%s real=%s' % (k, v, tag, ok, real))

    # 合成开关是窗口管理器启动时读的；不重载就等于"写了但没生效"。
    if shutil.which('xfwm4') and os.environ.get('DISPLAY'):
        r = sh('xfwm4 --replace >/dev/null 2>&1 &')
        time.sleep(0.6)
        log('xfwm4 reload requested (%s)' % ('ok' if r is not None else 'failed'))


def write_caps(h, tag):
    import platform
    arch = str(h.get('arch') or platform.machine() or '').lower()
    x86_64 = arch in ('x86_64', 'amd64')
    arm64 = arch in ('aarch64', 'arm64')
    if x86_64:
        wine_feat = {'state': 'ok' if h.get('wine') else 'available',
                     'reason': 'x86_64：可用「兼容层」一键安装 Wine；未装时 state=available'}
    else:
        wine_feat = {'state': 'unsupported',
                     'reason': '架构 %s 不提供 Wine 兼容层（目前仅 x86_64）' % (arch or '?')}
    if x86_64 or arm64:
        way_feat = {'state': 'ok' if not h.get('vm') else 'limited',
                    'reason': '需要内核 binder；虚拟机/容器内可能不可用'}
    else:
        way_feat = {'state': 'unsupported',
                    'reason': '架构 %s 不支持 Waydroid' % (arch or '?')}
    caps = {
        'arch': arch, 'env': 'vm' if h.get('vm') else 'bare', 'profile': tag,
        'mem_mb': h.get('mem_mb'),
        'features': {
            'wine_exe': wine_feat,
            'waydroid_apk': way_feat,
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
            # /etc 必须 root；普通用户写会失败，旧版还把失败当成功记日志。
            content = ('MESA_LOADER_DRIVER_OVERRIDE=virpipe\nLIBGL_ALWAYS_SOFTWARE=0\n')
            try:
                r = subprocess.run(['sudo', '-n', 'tee', '/etc/environment.d/avery-gpu.conf'],
                                   input=content, capture_output=True, text=True, timeout=10)
                log('virgl hint %s (paravirt gpu)' % ('written' if r.returncode == 0 else 'skipped: no sudo'))
            except Exception as e:
                log('virgl hint failed: %s' % e)
    write_caps(h, tag)
    print('适配完成：%s 档（vm=%s, arch=%s）' % (tag, h.get('vm'), h.get('arch')))


if __name__ == '__main__':
    main()
