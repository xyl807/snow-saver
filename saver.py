import argparse
import fcntl
import os, subprocess, signal
from pathlib import Path
parser = argparse.ArgumentParser(prog="snow-saver", allow_abbrev=False,
                                 description="立即启动屏保，移动鼠标或按键退出。")
parser.add_argument("--manual", action="store_true", help=argparse.SUPPRESS)
parser.add_argument("--preview", action="store_true", help="预览 8 秒后自动退出")
args = parser.parse_args()
manual = args.manual or args.preview

import gi
gi.require_version('Gtk', '3.0')
from gi.repository import Gio, GLib, Gtk, Gdk
from runtime import xsnow_command
try:
    from gi.repository import GLibUnix
    signal_add = GLibUnix.signal_add
except ImportError:
    signal_add = GLib.unix_signal_add
# GNOME can start the user unit before XWayland accepts connections.
# Exit on failure so systemd retries with the updated session environment.
if Gdk.Display.get_default() is None:
    raise SystemExit("snow-saver: GTK 无法连接显示器，请等待图形会话就绪。")

xsnow, snow_env = xsnow_command()
base = Path(__file__).resolve().parent
bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
windows, children = [], []
# Only hold the lock while rendering. The idle watcher keeps running.
lock = open(Path(GLib.get_user_runtime_dir()) / "snow-saver.lock", "a")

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
    fcntl.flock(lock, fcntl.LOCK_UN)
    if manual:
        Gtk.main_quit()
    return False
def show():
    global wait_for_input
    try:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        if manual:
            print("屏保已在运行。")
            Gtk.main_quit()
        else:
            # A manual run owns this idle period, even if it ends on a timer.
            wait_for_input = True
        return
    d = Gdk.Display.get_default()
    pointer = d.get_default_seat().get_pointer()
    origin = pointer.get_position()[1:]
    def motion(widget, event):
        if pointer.get_position()[1:] != origin:
            close()
        return False
    for i in range(d.get_n_monitors()):
        w = Gtk.Window()
        windows.append(w)
        w.set_app_paintable(True)
        w.set_title('snow-saver')
        w.set_decorated(False)
        w.set_skip_taskbar_hint(True)
        w.set_keep_above(True)
        w.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK)
        w.connect('motion-notify-event', motion)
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
delay = max(1, int(os.getenv("SNOW_IDLE_SECONDS", "120"))) * 1000
last = 0
wait_for_input = False
def check():
    global last, wait_for_input
    try:
        now = idle()
        if now < last or now < delay:
            wait_for_input = False
        if windows:
            if now < last or (not manual and now < delay) or blocked() or any(p.poll() is not None for p in children):
                close()
        elif (manual or (now >= delay and not wait_for_input)) and not blocked():
            show()
        elif manual:
            print("桌面已锁定或应用正在阻止屏保。")
            Gtk.main_quit()
        last = now
    except Exception as err:
        print(err)
        close()
    if not manual or windows:
        GLib.timeout_add(180 if windows else min(5000, max(1000, delay-last)), check)
    return False
def stop():
    close()
    if not manual:
        Gtk.main_quit()
    return False
signal_add(GLib.PRIORITY_DEFAULT,signal.SIGTERM,stop)
signal_add(GLib.PRIORITY_DEFAULT,signal.SIGINT,stop)
if args.preview:
    GLib.timeout_add(8000,stop)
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
