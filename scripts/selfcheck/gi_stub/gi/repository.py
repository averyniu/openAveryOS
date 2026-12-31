class _Meta(type):
    def __getattr__(cls, name):
        if name.startswith("__"):
            raise AttributeError(name)
        c = _Meta(name, (object,), {"__init__": lambda self, *a, **k: None})
        setattr(cls, name, c)
        return c

class Stub(metaclass=_Meta):
    def __init__(self, *a, **k):
        pass
    def __getattr__(self, name):
        return Stub()

Gtk = Stub
Gdk = Stub
GdkPixbuf = Stub
GdkPixbuf.Pixbuf = Stub
GLib = Stub
Pango = Stub
Gio = Stub
GObject = Stub
