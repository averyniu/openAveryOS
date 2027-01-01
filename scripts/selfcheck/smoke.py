# Copyright (c) 2026-2027 牛宗瀚Avery
# SPDX-License-Identifier: GPL-3.0-or-later
"""无桌面导入冒烟：用最小 gi 桩把 28 个面板逐个 import，验证模块级代码能跑。"""
import os, sys, glob, importlib.util
SELF = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(SELF))
sys.path.insert(0, os.path.join(SELF, 'gi_stub'))
sys.path.insert(0, os.path.join(ROOT, 'src', 'opt', 'avery'))
os.environ.setdefault('DISPLAY', ':0')
os.environ.setdefault('HOME', '/tmp/smokehome')
os.makedirs('/tmp/smokehome', exist_ok=True)
ok, bad = [], []
for p in sorted(glob.glob(os.path.join(ROOT, 'src', 'opt', 'avery', '*.py'))):
    name = os.path.basename(p)[:-3].replace('-', '_')
    spec = importlib.util.spec_from_file_location(name, p)
    m = importlib.util.module_from_spec(spec)
    try:
        spec.loader.exec_module(m)
        ok.append(name)
    except Exception as e:
        bad.append((name, "%s: %s" % (type(e).__name__, e)))
print("import OK:", len(ok))
for n, e in bad:
    print("FAIL", n, e)
