import os, sys, importlib.util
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
assert all('%' not in a['_exec'] for a in apps)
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
