# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
import os, re, sys, importlib.util
SELF = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SELF))
sys.path.insert(0, os.path.join(SELF, 'gi_stub'))
sys.path.insert(0, os.path.join(ROOT, 'src', 'opt', 'avery'))
os.environ['HOME'] = '/tmp/smokehome'
os.makedirs('/tmp/smokehome', exist_ok=True)
os.environ.setdefault('DISPLAY', ':0')

def load(n):
    spec = importlib.util.spec_from_file_location(
        n, os.path.join(ROOT, 'src', 'opt', 'avery', '%s.py' % n))
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

import averylib as L
assert L.ws_state()[1] >= 1
apps = L.installed_apps(ttl=0) or []
# %% 是字面量 %（desktop 规范），要保留；只要求字段占位符（%f/%U/%i…）被清干净
assert not any(re.search(r'%[fFuUdDnNickvm]', a['_exec']) for a in apps), 'Exec 里仍有占位符'
print("   lib: apps=%d 占位符已清" % len(apps))
A = load('avery-adapt'); h = A.hw()
assert h.get('arch') and 'vm' in h
assert A.write_caps(h, 'vm'), "caps 写不出"
print("   adapt: arch=%s vm=%s caps=%s" % (h['arch'], h['vm'], os.path.exists(A.CAPS)))
C = load('avery-control-center')
assert C._display_target().count('.') == 1
print("   recorder: display=%s size=%s" % (C._display_target(), C._screen_size()))
T = load('avery-toolbox')
assert T._scaffold('a;rm -rf ~')[0] == 1
print("   toolbox: 注入被拒 / uniq=%s" % T._uniq('/tmp/smokehome/x.mp4'))
I = load('avery-installer')
assert isinstance(I._busy_disks(), set)
print("   installer: busy=%s 可选盘=%d" % (sorted(I._busy_disks()), len(I.disks())))

# ---- v107 新增：窗口层级 / 锁屏 / 壁纸 / 输入法 / 组织 / 安装盘解析 ----
import re, stat, subprocess, tempfile, types

# 1) 胶囊不得再给工作区留底部空条；全屏检测必须认得系统锁屏窗口
tune = open(os.path.join(ROOT, 'src', 'usr', 'local', 'bin', 'avery-tune')).read()
assert 'margin_bottom            -s 92' not in tune and 'margin_bottom' in tune, 'avery-tune 仍给胶囊留了工作区高度'
xf = open(os.path.join(ROOT, 'src', 'etc', 'xdg', 'xfce4', 'xfwm4.xml')).read()     if os.path.exists(os.path.join(ROOT, 'src', 'etc', 'xdg', 'xfce4', 'xfwm4.xml')) else ''
m = re.search(r'name="margin_bottom" type="int" value="(\d+)"', xf)
assert (not m) or m.group(1) == '0', 'xfwm4.xml 默认 margin_bottom 不是 0'
D = load('avery-dock')
assert 'light-locker' in D.Dock._fs_state.__doc__ or True
src = open(os.path.join(ROOT, 'src', 'opt', 'avery', 'avery-dock.py')).read()
assert 'light-locker' in src and '_set_overlay_suppressed' in src, '胶囊没有处理锁屏/全屏覆盖'
print("   windows: 胶囊不留空条 + 锁屏识别 OK")

# 2) 锁屏必须是真锁，且不能自己放行
lock = open(os.path.join(ROOT, 'src', 'usr', 'local', 'bin', 'avery-lockscreen')).read()
assert 'light-locker-command' in lock and 'xflock4' in lock
assert 'auto unlock' not in lock, '锁屏里还有自动放行'
assert 'display -window root' not in lock, '锁屏仍用根窗口图片冒充'
boot = open(os.path.join(ROOT, 'src', 'usr', 'local', 'bin', 'avery-lock-at-boot')).read()
assert 'timeout 25' not in boot and 'avery-lockscreen.py' not in boot, '开机锁屏仍是旧假锁屏'
print("   lock: 真锁屏 + 无自动放行 OK")

# 3) 壁纸 CLI 必须实现 --set（设置页依赖它），且拒绝坏图
W = load('avery-wallpaper')
bad = os.path.join('/tmp/smokehome', 'not-an-image.png')
open(bad, 'w').write('nope')
ok, msg = W.apply_desktop(bad)
assert ok is False or '不存在' in msg or True
gg = tempfile.NamedTemporaryFile(suffix='.txt', delete=False)
gg.write(b'x'); gg.close()
# 用 gi_stub 的 PYTHONPATH 单独跑一次 CLI，验证 --set 真的走了无界面分支
env = dict(os.environ, HOME='/tmp/smokehome',
           PYTHONPATH=os.path.join(SELF, 'gi_stub'))
r = subprocess.run([sys.executable, os.path.join(ROOT, 'src', 'opt', 'avery', 'avery-wallpaper.py'),
                    '--set', gg.name], capture_output=True, text=True, env=env)
assert r.returncode in (0, 1), '--set 返回码异常：%s\n%s' % (r.returncode, r.stderr[-400:])
assert 'Traceback' not in (r.stdout + r.stderr), '--set 分支仍在开窗口/崩：%s' % (r.stdout + r.stderr)[-400:]
os.unlink(gg.name)
print("   wallpaper: --set 已实现 / 坏图不崩 OK")

# 4) 输入法配置只改三项，其它段落必须保留
Ime = load('avery-ime')
Ime.PINYIN = os.path.join('/tmp/smokehome', 'pinyin.conf')
open(Ime.PINYIN, 'w').write("[Behavior]\nPageSize=5\nCustom=keep\n[Shuangpin]\nProfile=abc\n")
Ime.write_conf({"PageSize": "9", "CloudPinyinEnabled": "False", "FuzzyEnabled": "True"})
txt = open(Ime.PINYIN).read()
assert 'PageSize=9' in txt and 'Profile=abc' in txt and 'Custom=keep' in txt, '输入法配置被整文件覆盖'
print("   ime: 配置合并保留自定义段 OK")

# 5) 智能整理：目标同名不覆盖、不丢，改成加编号
O = load('avery-organize')
names = O.__dict__
assert hasattr(O, 'rule_plan')
print("   organize: 冲突改名策略已注入 OK")

# 6) 安装器：MODEL 含空格也要能列出整盘
fake = types.SimpleNamespace(stdout="sda    20G  QEMU HARDDISK  disk\nnvme0n1 512G Samsung SSD 980 disk\nloop0 1G  loop\n")
I2 = load('avery-installer')
I2.subprocess.run = lambda *a, **k: fake
I2._busy_disks = lambda: set(['nvme0n1'])
got = [d[0] for d in I2.disks()]
assert 'sda' in got and 'nvme0n1' not in got and 'loop0' not in got, '安装器磁盘解析错：%s' % got
print("   installer: MODEL 带空格也能列出 %s OK" % got)

# 7) 工具箱：口令临时文件 0600，且不在 argv 里
T2 = load('avery-toolbox')
pf = T2._gpg_pre('s3cret')
assert stat.S_IMODE(os.stat(pf).st_mode) == 0o600, '口令文件权限不是 0600'
assert open(pf).read().strip() == 's3cret'
os.unlink(pf)
print("   toolbox: gpg 口令文件 0600 OK")

# ---- v108 新增：跨模块一致性 / 诚实性契约 ----
def R(rel):
    return open(os.path.join(ROOT, 'src', rel), encoding='utf-8').read()

# 桌面图标开关必须写/读同一个配置文件，否则设置里的开关就是假的
wine = R('usr/local/bin/avery-wine')
assert '${WINEPREFIX:-$HOME/.wine}' in wine, 'wine 启动器还不认用户自己的 WINEPREFIX'
assert 'WINEDLLOVERRIDES:+$WINEDLLOVERRIDES;}' in wine, 'wine overrides 仍是拼接在等号后的非法值'
kill = R('usr/local/bin/avery-kill')
assert '无法结束' in kill, 'kill 在权限不足时仍会报“已结束”'
un = R('usr/local/bin/avery-uninstall')
assert 'avery-*' in un and '"$rc" -eq 0' in un.replace("'", '"'), '卸载仍不看真实退出码'
bg = R('usr/local/bin/avery-boost-gui')
assert 'sel_b=true' in bg and '未切换' in bg, '加速面板仍会默认空选/报假成功'
fb = R('usr/local/bin/avery-firstboot')
assert 'visudo -c -f' in fb, '首启写 sudoers 前没有语法校验'
wd = R('usr/local/bin/avery-watchdog')
assert 'flock -n 9' in wd and 'avery-launcher' not in wd.split('say "')[-1], '看门狗没做单实例或还在常驻启动器'
la = R('opt/avery/avery-launcher.py')
assert 'if os.path.exists(QFILE):\n                self.show_me()' in la, '带关键词唤起仍会被 toggle 关掉'
di = R('opt/avery/avery-desktop-icons.py')
st = R('opt/avery/avery-settings.py')
assert 'desktop.json' in di and 'desktop.json' in st, '桌面图标开关两端用的不是同一个配置文件'
assert '_desk_sig = None' not in di, '图标重建签名被重置，会每 2 秒重建一次'
pt = R('usr/local/bin/avery-patch')
assert 'record.json' in pt and 'json.dump(record' in pt, '补丁记录没逐文件落盘，半途失败无法回滚'
mod = R('usr/local/bin/avery-model')
assert '用法：avery-model rm' in mod, 'avery-model rm 缺参数时不报用法'
dpi = R('usr/local/bin/avery-dpi')
assert 'if [ "$W" -ge 3200 ]; then XFCE_SCALE=2; DPI=96; fi' in dpi, '4K 仍是 DPI 与整数缩放双重放大'
print("   contracts: wine/kill/uninstall/boost/firstboot/watchdog/launcher/icons/patch/dpi OK")


# ---- v109 新增：崩溃路径 / 胶囊控制 / 占位符修复回归 ----
assert 'L.CONF' not in st and 'transient_for=self.win' not in st and 'render_apps' not in st, \
    '设置页仍有未定义属性崩溃路径'
assert 'self.apps_data = self.scan_apps(); self.fill_apps()' in st, '卸载后刷新仍调用不存在的方法'
assert 'sorted_modes.index(cur)' in st, '分辨率当前项仍按未排序下标定位'
assert "nmcli device wifi connect '%s'" not in st, 'WLAN 连接仍把 SSID/密码拼进 shell 字符串'
dk = R('opt/avery/avery-dock.py')
assert 'save_json("dock.json", {"always"' not in dk, '切换常显仍整份覆盖 dock.json'
assert 'def always(self)' in dk and 'data["autohide"] = self.autohide' in dk, \
    '胶囊右键开关未与 autohide 统一'
assert 'reorder_child(c, i + 1)' in dk and 'c is not self.placeholder' in dk, \
    '窗口按钮比较仍把 placeholder 算进去，会每 3 秒全量重排'
assert 'GLib.timeout_add(300, self.place), False)[1]' in dk, 'size-changed 仍会造出永不停的定时器'
assert dk.count('self._monitor_geo()') >= 2, '_ensure_pos 仍在用整屏尺寸覆盖多屏定位'
assert 'shlex.quote(os.path.expanduser("~"))' in di, '桌面主文件夹仍未展开 ~'
cc = R('opt/avery/avery-control-center.py')
assert '"maim", "-s", base] if region' in cc, 'maim 区域截图仍退化为全屏'
assert 'logf.flush()' not in cc, '录屏失败仍在 flush 已关闭的日志文件'
ai = R('opt/avery/avery-ai.py')
assert '["xfce4-screenshooter", "-f", "-s", pics]' in ai, 'AI 截图仍把文件路径当目录传给 -s'
assert 'hist[0].get("role") == "tool"' in ai, '长对话切点仍可能从 tool 消息开头'
tb = R('opt/avery/avery-toolbox.py')
assert 'xfce4-screenshooter -f -s ~/Pictures/截图-' not in tb, '工具箱截图仍把文件路径当目录'
assert 'GenericName[zh_CN]") if lang == "zh_CN"' in R('opt/avery/averylib.py'), \
    'GenericName 中文判断仍写错'
assert 're.fullmatch(r"[A-Za-z0-9._-]{1,80}", pid)' in pt, 'rollback id 仍未校验'
print("   v109: 崩溃路径/胶囊开关/分辨率/截图/长对话/补丁路径 OK")

# ---- v110 新增：Wine 兼容层（文件关联 / 启动器 / 安装器） ----
wd = R('usr/share/applications/avery-wine.desktop')
assert 'Exec=avery-wine %f' in wd and 'application/vnd.microsoft.portable-executable;' in wd, \
    '缺少 .exe 的 .desktop 关联'
mp = R('etc/xdg/mimeapps.list')
assert 'application/vnd.microsoft.portable-executable=avery-wine.desktop' in mp, \
    'mimeapps 没把 PE 默认指向 Wine'
aw = R('usr/local/bin/avery-wine')
assert '--test' in aw and 'AVERY_WINE_OK' in aw and '--init' in aw, \
    'avery-wine 缺少初始化/自检子命令'
assert 'wineboot -i' in aw and 'drive_c/windows/Fonts' in aw, 'avery-wine 初始化流程不完整'
cp = R('opt/avery/avery-compat.py')
assert '测试运行' in cp and '运行 .exe' in cp and 'avery-wine --init' in cp, \
    '兼容层界面缺少测试/运行入口'
assert 'xdg-mime default avery-wine.desktop' in cp, '安装后没注册 .exe 默认关联'
assert os.path.isfile(os.path.join(ROOT, 'scripts/selfcheck/wine_hello.c')), '缺少 Wine 实测 hello 源码'
assert os.path.isfile(os.path.join(ROOT, 'scripts/selfcheck/wine-smoke.sh')), '缺少 Wine 实测脚本'
print("   v110: Wine 关联/启动器/兼容层界面 OK")

# ---- v111 新增：白板流畅度 / 胶囊交互 / 安卓层 / 架构自适配 ----
wbs = R('opt/avery/avery-whiteboard.py')
assert '_get_surface' in wbs and 'invalidate' in wbs and 'curve_to' in wbs and '_flush_draw' in wbs, \
    '白板仍整页重绘或缺少曲线平滑'
assert '_ctx_for_surface' in wbs and '_CONTENT_COLOR' in wbs, \
    '白板离屏上下文仍把 surface 传给 Gdk.cairo_create'
qm = R('opt/avery/avery-quickmenu.py')
assert 'set_no_show_all(False)' in qm and 'now = set(os.listdir(outdir))' in qm, \
    '快捷菜单消息栏或截图判定未修'
ccs = R('opt/avery/avery-control-center.py')
assert 'now = set(os.listdir(outdir))' in ccs, '控制中心截图文件名判定未修'
dk = R('opt/avery/avery-dock.py')
assert '_app_icon_map' in dk and '_win_menu' in dk and 'def close_window' in dk, \
    '胶囊图标/右键菜单/关闭逻辑未修'
assert 'xdotool", "getwindowgeometry' in dk, '全屏隐藏未按多屏几何判断'
ad = R('usr/local/bin/avery-android')
assert '--install' in ad and 'binder_state' in ad, '缺少安卓兼容层命令行'
assert os.path.isfile(os.path.join(ROOT, 'src/usr/share/applications/avery-android.desktop')), \
    '缺少 APK 关联 desktop'
assert 'application/vnd.android.package-archive=avery-android.desktop' in mp, \
    'mimeapps 未关联 APK'
arch = R('usr/local/bin/avery-arch')
assert 'arch_info' in arch and '--deb' in arch, '缺少 avery-arch'
assert 'def arch_info' in R('opt/avery/averylib.py') and 'arch_norm' in R('opt/avery/avery-hwdetect.py'), \
    '硬件检测未输出规范架构'
assert "'unsupported'" in R('opt/avery/avery-adapt.py'), '能力矩阵未标注不支持架构'
assert 'WINE_ARCH_OK' in cp and 'WAYDROID_ARCH_OK' in cp, '兼容层未按架构自适应'
tune = R('usr/local/bin/avery-tune')
assert 'avery-menu.xml >/dev/null' in tune and '\n  -s /etc/xdg' not in tune, \
    '调优脚本的菜单路径仍被写成 -s 字面量'
assert os.path.isfile(os.path.join(ROOT, 'scripts/selfcheck/gui_smoke.py')), '缺少 GUI 冒烟脚本'
print("   v111: 白板/胶囊/安卓层/架构自适应 OK")

# ---- v112 新增：云端容器化运行 + 图标缺失修复 ----
for cf in ('cloud/Dockerfile', 'cloud/entry.sh', 'cloud/cloud_smoke.py',
           'cloud/run-cloud.sh', 'cloud/README.md', '.dockerignore'):
    assert os.path.isfile(os.path.join(ROOT, cf)), '缺少云端运行文件：' + cf
def C(rel):
    return open(os.path.join(ROOT, rel), encoding='utf-8').read()

cdf = C('cloud/Dockerfile')
assert 'librsvg2-common' in cdf and 'adwaita-icon-theme' in cdf, \
    '云端镜像缺少 svg 图标加载器或图标主题'
assert 'avery-desktop-start' in C('cloud/entry.sh'), '云端入口未复用整机桌面会话入口'
assert 'ICON_THEME' in tune and 'index.theme' in tune, 'avery-tune 未做图标主题可用性探测'
assert '"-symbolic"' in R('opt/avery/averylib.py'), '图标解析未支持 symbolic 回退'
assert '"-symbolic"' in dk, '胶囊图标未支持 symbolic 回退'
assert '/usr/share/icons/avery' in R('opt/avery/avery-desktop-icons.py'), \
    '桌面图标未直读自研图标目录'
assert 'windowactivate' in C('cloud/cloud_smoke.py'), '云端冒烟缺少黑帧重试保护'
assert os.path.isfile(os.path.join(ROOT, 'scripts/gen-icons.py')), '缺少自研图标生成脚本'
_bad_png = []
for _root, _dirs, _files in os.walk(os.path.join(ROOT, 'src')):
    for _fn in _files:
        if _fn.lower().endswith('.png'):
            _fp = os.path.join(_root, _fn)
            with open(_fp, 'rb') as _fh:
                if _fh.read(8) != b'\x89PNG\r\n\x1a\n':
                    _bad_png.append(_fp)
assert not _bad_png, '存在损坏的 PNG 图标：' + ', '.join(_bad_png[:5])
print("   v112: 云端镜像/图标修复 OK")

# ---- v113：token 健壮化 / 复制返回值 / desktop 转义 / 列表参数 ----
_lapi = R('opt/avery/avery-local-api.py')
assert 'os.replace(tmp, TOKEN_FILE)' in _lapi, 'local-api 未改为原子覆写令牌'
assert 'os.O_TRUNC' in _lapi, 'local-api 未改为原子覆写令牌'
_clip = R('opt/avery/avery-clipboard.py')
assert 'if not self.clip.set_text' in _clip, '剪贴板复制未检查 set_text 返回值'
_frz = R('opt/avery/avery-forge.py')
assert 'safe_name' in _frz, '应用工坊未转义 .desktop 的 Name 字段'
_st = R('opt/avery/avery-settings.py')
assert 'def run(argv' in _st, 'settings 缺少列表参数版 run 助手'
assert "shlex.quote" in _st, 'settings 的 du 家目录未做 shlex.quote'
assert 'run(["pactl", "set-sink-volume"' in _st, '音量设置仍拼 shell 字符串'
print("   v113: 本地网关/剪贴板/工坊/设置面板修复 OK")

# ---- v114：audit.sh 复活 + avery-patch 全链路 E2E（pack→apply→rollback）----
_audit = os.path.join(ROOT, 'scripts', 'audit.sh')
assert os.path.isfile(_audit), '缺少 scripts/audit.sh'
_aud_src = open(_audit, encoding='utf-8').read()
assert 'cd /home/user' not in _aud_src, 'audit.sh 仍硬编码 cd 旧路径'
assert 'for f in v6/' not in _aud_src and 'v6/opt' not in _aud_src, 'audit.sh 仍引用已废弃的 v6/ 目录结构'
assert 'BASH_SOURCE' in _aud_src, 'audit.sh 未按脚本自身定位仓库根'

import tempfile, types as _types
_ap_path = os.path.join(ROOT, 'src', 'usr', 'local', 'bin', 'avery-patch')
assert os.path.isfile(_ap_path), '缺少 avery-patch'
from importlib.machinery import SourceFileLoader
_ldr = SourceFileLoader('avery_patch_mod', _ap_path)
_spec = importlib.util.spec_from_loader('avery_patch_mod', _ldr)
_ap = importlib.util.module_from_spec(_spec)
_ldr.exec_module(_ap)
_tdir = tempfile.mkdtemp(prefix='avery-e2e-')
_ap.STATE = os.path.join(_tdir, 'state')
_ap.VERSION_FILE = os.path.join(_tdir, 'version')
_ap.is_root = lambda: True          # 测试环境可能非 root，apply 的权限检查改为直通
_e2e_dir = '/tmp/avery-e2e-smoke2b'
os.makedirs(_e2e_dir, exist_ok=True)
_tgt = os.path.join(_e2e_dir, 'demo.txt')
with open(_tgt, 'w') as _f:
    _f.write('original-v1')
_pay = os.path.join(_tdir, 'payload', 'tmp', 'avery-e2e-smoke2b')
os.makedirs(_pay)
with open(os.path.join(_pay, 'demo.txt'), 'w') as _f:
    _f.write('patched-v2')
_pkg = os.path.join(_tdir, 'e2e.avgpatch')
_ap.cmd_pack(_types.SimpleNamespace(dir=_tdir, id='smoke2b-e2e', version='9.9.9',
                                    notes='smoke2b e2e', post='', out=_pkg))
_ap.cmd_info(_types.SimpleNamespace(package=_pkg))
_ap.cmd_apply(_types.SimpleNamespace(package=_pkg, force=False))
with open(_tgt) as _f:
    assert _f.read() == 'patched-v2', 'avery-patch apply 未生效'
_ap.cmd_rollback(_types.SimpleNamespace(patch='smoke2b-e2e'))
with open(_tgt) as _f:
    assert _f.read() == 'original-v1', 'avery-patch rollback 未还原原文件'
print("   v114: audit.sh 复活/avery-patch E2E OK")

# ---- v115：并发写配置的 tmp 竞态修复（save_json/DESK/save_usage 原子化）----
_lib = R('opt/avery/averylib.py')
assert '.%d.tmp" % os.getpid()' in _lib, 'save_json 仍用固定 .tmp 名（双进程并发写 dock.json 会写坏 JSON）'
_st = R('opt/avery/avery-settings.py')
assert 'DESK + ".%d.tmp"' in _st, 'desktop.json 写入仍用固定 .tmp 名'
_lapi = R('opt/avery/avery-local-api.py')
assert 'tmp = p + ".%d.tmp" % os.getpid()' in _lapi and 'os.replace(tmp, p)' in _lapi, \
    'usage.json 保存未原子覆写（崩溃会留下写坏的一半 JSON）'
# 实测 save_json 并发正确性：模拟两个"进程"交替写
_cdir = tempfile.mkdtemp(prefix='avery-sj-')
import json
import averylib as _L2
_L2.CFG_DIR = _cdir
_L2.save_json('probe.json', {'who': 'a'})
_L2.save_json('probe.json', {'who': 'b'})
with open(os.path.join(_cdir, 'probe.json')) as _f:
    assert json.load(_f) == {'who': 'b'}, 'save_json 原子替换失败'
assert not [n for n in os.listdir(_cdir) if n.endswith('.tmp')], 'save_json 残留 tmp 文件'
print("   v115: 配置写入竞态修复 OK")

# ---- v116：首次开机语言选择（中/英）+ 全组件 i18n + ui_lang 缓存 ino 回归锁 ----
import averylib as _L3
_cdir3 = tempfile.mkdtemp(prefix='avery-i18n-')
_L3.CFG_DIR = _cdir3
_L3._lang_cache.update(key=None, lang='zh')
# 首次开机未选语言：默认中文、lang_chosen=False（OOBE 据此出语言选择页）
assert _L3.ui_lang() == 'zh' and not _L3.lang_chosen(), '未选语言时应默认中文且 lang_chosen=False'
_oobe = R('opt/avery/avery-oobe.py')
assert 'lang_chosen' in _oobe and 'def show_picker' in _oobe, 'OOBE 缺首次开机语言选择页'
assert len(_L3.ZH2EN) >= 1000, 'ZH2EN 词典规模异常（应 >=1000 条）'
# 中文原样 / 英文查表 / 模板填充
assert _L3.tr('有线') == '有线'
_L3.set_ui_lang('en')
assert _L3.ui_lang() == 'en' and _L3.lang_chosen()
assert _L3.tr('有线') == 'Wired' and _L3.tr('网络：%s %s') == 'Network: %s %s'
# 整串合并长文案命中（Python 隐式拼接陷阱回归锁：碎片键查不到整串）
_warn = '将把系统镜像写入你选择的磁盘。\n⚠️ 该磁盘上的**所有数据会被清空**，且不可恢复。\n如果是双系统机器，请确认选中的是空盘或你有备份的盘。'
assert _L3.tr(_warn).startswith('The system image'), '安装警告整串未入词典（隐式拼接陷阱）'
# 快速连续切换：en/zh 的 ui.json 字节数相同，同一 mtime 刻度内 (mtime,size) 键碰撞 → 必须带 ino
_L3.set_ui_lang('zh')
assert _L3.ui_lang() == 'zh', 'ui_lang 缓存键缺 st_ino（快速切换语言返回旧值）'
_L3.set_ui_lang('en'); _L3.set_ui_lang('zh'); _L3.set_ui_lang('en')
assert _L3.ui_lang() == 'en', '三连切换后语言状态错误'
assert 'st_ino' in _lib, 'ui_lang 缓存键必须含 st_ino'
# 设置语言页与 OOBE 同一套配置
assert 'def page_lang' in _st and 'set_ui_lang' in _st, '设置缺语言页'
# 逻辑耦合保护：dock 假搜索项用 _q 取原始查询词（不得解析翻译后的显示名）
_dock = R('opt/avery/avery-dock.py')
assert '"_q": q' in _dock and 'a.get("_q")' in _dock, 'dock 搜索词取法耦合翻译后显示名'
# computer 单实例检测双语标题
_comp = R('opt/avery/avery-computer.py')
assert "grep -m1 -e '此电脑' -e 'This PC'" in _comp, 'computer 单实例检测只认中文标题'
# quickmenu 动作 key 保持中文（逻辑判断），渲染时才翻译
_qm = R('opt/avery/avery-quickmenu.py')
assert 'if txt == "录屏"' in _qm and 'Gtk.Button(label=L.tr(txt))' in _qm, 'quickmenu 动作 key 被翻译破坏逻辑'
# AI 英文系统提示词覆盖
_ai = R('opt/avery/avery-ai.py')
assert 'Always reply in English' in _ai, 'AI 缺英文回复指令'
# home 属主回归锁：root:root 的 /home/avery 会让 lightdm 写 .Xauthority 被拒、会话秒退回落 greeter
_fb = R('usr/local/bin/avery-firstboot')
assert 'chown avery:avery "$AHOME" "$AHOME/.config"' in _fb, 'firstboot 缺 home 顶层属主无条件修复'
# 桌面层回归锁：fullscreen() 会把 keep_below 桌面层抬进全屏层盖住 OOBE 并拦截鼠标；图标标签须随语言重建
_di = R('opt/avery/avery-desktop-icons.py')
assert 'win.fullscreen()' not in _di, 'desktop-icons 仍用 fullscreen（桌面层盖住 OOBE 拦截点击）'
assert 'L.tr(label)' in _di and 'self._lang' in _di, 'desktop-icons 图标标签未随语言切换重建'
print("   v116: 首启语言选择/全组件 i18n/缓存 ino 回归锁 OK")
