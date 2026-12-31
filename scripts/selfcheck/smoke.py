import os, sys, glob, importlib.util, traceback
sys.path.insert(0, 'work/gi_stub')
sys.path.insert(0, 'openAveryOS/src/opt/avery')
os.environ.setdefault('DISPLAY', ':0')
os.environ.setdefault('HOME', '/tmp/smokehome')
os.makedirs('/tmp/smokehome', exist_ok=True)
ok, bad = [], []
for p in sorted(glob.glob('openAveryOS/src/opt/avery/*.py')):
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
