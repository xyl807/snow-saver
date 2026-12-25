import os, sys, subprocess, time, signal
from pathlib import Path
import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gio, GLib, Gtk, Gdk
from runtime import xsnow_command
try:
    from gi.repository import GLibUnix
    signal_add = GLibUnix.signal_add
except ImportError:
    signal_add = GLib.unix_signal_add
xsnow, snow_env = xsnow_command()
base = Path(__file__).resolve().parent
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
windows, children = [], []
def query(name, path, method, args=None):
    return bus.call_sync('org.gnome.'+name, '/org/gnome/'+path, 'org.gnome.'+name,
                         method, args, None, Gio.DBusCallFlags.NONE, 1500, None).unpack()[0]
def idle():
    return query('Mutter.IdleMonitor','Mutter/IdleMonitor/Core','GetIdletime')
def blocked():
    return (query('ScreenSaver','ScreenSaver','GetActive') or
            query('SessionManager','SessionManager','IsInhibited', GLib.Variant('(u)',(8,))))
def close(*args):
    for p in children:
        if p.poll() is None:
            p.terminate()
    for w in windows:
        w.destroy()
    windows.clear()
    for p in children:
        try:
            p.wait(timeout=0.4)
        except subprocess.TimeoutExpired:
            p.kill()
            p.wait()
    children.clear()
    if preview:
        Gtk.main_quit()
    return False
def show():
    d = Gdk.Display.get_default()
    for i in range(d.get_n_monitors()):
        w = Gtk.Window()
        windows.append(w)
        w.set_app_paintable(True)
        w.set_title('snow-saver')
        w.set_decorated(False)
        w.set_skip_taskbar_hint(True)
        w.set_keep_above(True)
        w.connect('delete-event', close)
        w.connect('key-press-event', close)
        w.connect('button-press-event', close)
        r = d.get_monitor(i).get_geometry()
        w.move(r.x, r.y)
        w.set_default_size(r.width, r.height)
        w.fullscreen_on_monitor(w.get_screen(), i)
        w.show_all()
        w.get_window().set_cursor(Gdk.Cursor.new_for_display(d,Gdk.CursorType.BLANK_CURSOR))
        render(w,i)
preview = '--preview' in sys.argv
delay = max(1, int(os.getenv("SNOW_IDLE_SECONDS", "120"))) * 1000
last = 0
def check():
    global last
    try:
        now = idle()
        if windows:
            if now < last or (not preview and now < delay) or blocked() or any(p.poll() is not None for p in children):
                close()
        elif (preview or now >= delay) and not blocked():
            show()
        elif preview:
            Gtk.main_quit()
        last = now
    except Exception as err:
        print(err)
        close()
    if not preview or windows:
        GLib.timeout_add(180 if windows else min(5000,max(500,delay-last)), check)
    return False
def stop():
    close()
    if not preview:
        Gtk.main_quit()
    return False
signal_add(GLib.PRIORITY_DEFAULT,signal.SIGTERM,stop)
if preview:
    GLib.timeout_add_seconds(8,stop)
GLib.idle_add(check)
from Xlib import display, X
from PIL import Image, ImageDraw, ImageFont
from datetime import datetime
from zoneinfo import ZoneInfo
zone = ZoneInfo(os.getenv("SNOW_TIMEZONE", "Asia/Shanghai"))
options = """-noconfig -nomenu -snowflakes 400 -flakecountmax 1800
-snowspeedfactor 135 -ssnowdepth 300 -keepsnowonscreen -fluffy
-keepsnowontrees -trees 6 -treetype 2 -treefill 16 -showbirds 0
-moon 1 -aurora 1 -auroraleft -aurorawidth 42 -aurorabrightness 24
-showsanta -stars 65""".split()
def render(w,i):
    xid = w.get_window().get_xid()
    def start():
        if w not in windows:
            return False
        try:
            paint(w,xid)
            children.append(subprocess.Popen([xsnow,'-id',str(xid),*options],env=snow_env))
        except Exception:
            import traceback
            traceback.print_exc()
            close()
        return False
    GLib.timeout_add(240,start)
def paint(w,xid):
    conn = display.Display()
    win = conn.create_resource_object('window',xid)
    geo = win.get_geometry()
    W,H = geo.width,geo.height
    pix = win.create_pixmap(W,H,geo.depth)
    gc = pix.create_gc()
    def put(x,y,img):
        stride = img.width*4
        step = 250000//stride
        raw = img.tobytes('raw','BGRX' if geo.depth==24 else 'BGRA')
        for j in range(0,img.height,step):
            pix.put_image(gc,x,y+j,img.width,min(step,img.height-j),X.ZPixmap,
                          geo.depth,0,raw[j*stride:(j+step)*stride])
    bg = Image.open(base/'fjord.jpg').resize((W,H),Image.Resampling.BILINEAR)
    if geo.depth==32:
        bg=bg.convert('RGBA')
    put(0,0,bg)
    x,y=W*32//100,H*13//100
    panel=bg.crop((x,y,W-x,H*38//100))
    digits=ImageFont.truetype('/usr/share/fonts/truetype/lato/Lato-Light.ttf',int(H*.144))
    datefont=ImageFont.truetype('/usr/share/fonts/truetype/lato/Lato-Regular.ttf',int(H*.024))
    stamp = None
    def tick():
        nonlocal stamp
        if w not in windows:
            return False
        now=datetime.now(zone)
        key=now.strftime('%Y%m%d%H%M')
        if key != stamp:
            frame=panel.copy()
            ink=ImageDraw.Draw(frame)
            for text,font,cy in [(now.strftime('%H:%M'),digits,.096),(now.strftime('%Y  /  %m  /  %d'),datefont,.203)]:
                ink.text((frame.width//2,int(H*cy)),text,font=font,anchor='mm',fill='#f1fcff')
            put(x,y,frame)
            conn.flush()
            stamp=key
        return True
    tick()
    win.change_attributes(background_pixmap=pix.id)
    win.clear_area()
    conn.sync()
    timer=GLib.timeout_add_seconds(1,tick)
    def release(*args):
        GLib.source_remove(timer)
        conn.close()
    w.connect('destroy',release)
Gtk.main()
