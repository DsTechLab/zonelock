#!/usr/bin/python3
"""VPN Kill Switch - control panel, notifications and optional tray icon (GTK 3)."""
import json
import os
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.realpath(__file__)))
import killswitch as ks

import gi
gi.require_version('Gdk', '3.0')
gi.require_version('Gtk', '3.0')
from gi.repository import Gdk, Gio, GLib, Gtk, Pango

Indicator = None
for _name in ('AyatanaAppIndicator3', 'AppIndicator3'):
    try:
        gi.require_version(_name, '0.1')
        Indicator = getattr(__import__('gi.repository', fromlist=[_name]), _name)
        break
    except (ValueError, ImportError, AttributeError):
        pass

APP_ID = 'org.vpnkillswitch.Panel'
NAME = 'VPN Kill Switch'
COLOR = {'connected': '#228c46', 'blocked': '#c82828', 'starting': '#b07800', 'paused': '#707070', 'setup': '#707070'}
CHECKS = ['AlwaysOn', 'AutoUnlockWhenVpnBack', 'AllowLan', 'BlockIPv6Leak',
          'SyncTimeZone', 'DisableLocationServiceOnVpn', 'RestoreSettingsWhenDisconnected', 'Autostart']

with open(os.path.join(os.path.dirname(os.path.realpath(__file__)), 'lang.json'), encoding='utf-8') as _f:
    LANG = json.load(_f)
IMG = os.path.join(os.path.dirname(os.path.realpath(__file__)), 'img')
CSS = b'''
.ks-page { background: #f4f7f8; color: #18222b; }
.ks-main { min-width: 156px; min-height: 156px; padding: 0; border-radius: 999px; border: 10px solid #d3d8da; background: #55636d; color: #ffffff; box-shadow: none; text-shadow: none; -gtk-icon-shadow: none; }
.ks-main label { font-weight: bold; font-size: 14px; color: #ffffff; }
.ks-main:focus { outline: 2px dotted #ffffff; outline-offset: -16px; }
.ks-main.connected { background: #0b6b55; border-color: #bfd9d3; } .ks-main.connected:hover { background: #095a48; }
.ks-main.blocked { background: #a8320f; border-color: #e9cac1; } .ks-main.blocked:hover { background: #902b0d; }
.ks-node { min-width: 72px; min-height: 72px; border-radius: 999px; border: 2px solid #c5d0d7; background: #ffffff; }
.ks-line { min-width: 104px; min-height: 6px; background-size: 20px 6px; background-repeat: repeat-x; }
.ks-line.connected { background-image: linear-gradient(to right, #0b6b55 60%, transparent 60%); }
.ks-line.blocked { background-image: linear-gradient(to right, #a8320f 60%, transparent 60%); }
.ks-line.paused { background-image: linear-gradient(to right, #55636d 60%, transparent 60%); }
.ks-line.closed { background-image: linear-gradient(to right, #c5d0d7 15%, transparent 15%); }
.ks-line.moving { animation: ks-flow 0.9s linear infinite; }
@keyframes ks-flow { from { background-position: 0px 0px; } to { background-position: 20px 0px; } }
.ks-tile { background: #ffffff; border: 2px solid #c5d0d7; border-radius: 10px; padding: 9px 14px; }
.ks-tile.good { border-color: #a9d3c6; } .ks-tile.bad { border-color: #d9663a; } .ks-tile.busy { border-color: #1d4f86; }
.ks-tile .name { color: #56646f; } .ks-tile .value { font-weight: bold; font-size: 17px; color: #18222b; }
.ks-tile .note { font-weight: bold; color: #46545f; } .ks-tile.good .note { color: #0b6b55; } .ks-tile.bad .note { color: #a8320f; } .ks-tile.busy .note { color: #1d4f86; }
.ks-head { font-size: 27px; font-weight: bold; } .ks-detail { font-size: 15px; color: #46545f; } .ks-quiet { color: #46545f; }
.ks-check { background: #1d4f86; color: #ffffff; font-weight: bold; padding: 10px 22px; border: none; box-shadow: none; text-shadow: none; }
.ks-check:hover { background: #163f6c; } .ks-check:disabled { background: #b9c6d3; color: #34424d; }
'''
TONES = {'connected': '#0b6b55', 'blocked': '#a8320f'}
PREFS = os.path.join(GLib.get_user_config_dir(), 'vpn-killswitch', 'panel.json')
lang = 'en'


def load_lang():
    try:
        with open(PREFS, encoding='utf-8') as f:
            code = json.load(f).get('Language')
        return code if code in LANG['names'] else 'en'
    except (OSError, ValueError, AttributeError):
        return 'en'


def save_lang(code):
    try:
        os.makedirs(os.path.dirname(PREFS), exist_ok=True)
        with open(PREFS, 'w', encoding='utf-8') as f:
            json.dump({'Language': code}, f)
    except OSError as e:
        print('Cannot save the language: %s' % e, file=sys.stderr)


def T(key, *args):
    """Text in the chosen language. Persian lines get a right-to-left mark and values stay left-to-right."""
    text = LANG['strings'][key][lang]
    if lang == 'fa':
        text = '\u200f' + text.replace('\n', '\n\u200f')
        args = ['\u2066%s\u2069' % a if '\u200f' not in str(a) else a for a in args]
    return text.format(*args) if args else text


def reason_of(st):
    if not st['reason_key']:
        return ''
    return T(st['reason_key'], *[T('none') if a == 'none' else a for a in st['reason_args']])


def error_of(e):
    key = getattr(e, 'key', '')
    if isinstance(e, ConnectionError):
        key = 'e_noservice'
    return T(key, *getattr(e, 'params', [])) if key in LANG['strings'] else str(e)


class Panel(Gtk.Application):
    def __init__(self):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.win = None
        self.last = None
        self.polling = False
        self.tray = None
        self.loaded = False
        self.page = 'home'
        self.switching = False
        self.told = self.version = self.shown = None
        self.connect('startup', self.on_startup)
        self.connect('command-line', self.on_command_line)

    # --- life cycle
    def on_startup(self, _):
        global lang
        lang = load_lang()
        css = Gtk.CssProvider()
        css.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), css, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.set_direction()
        if Indicator:
            self.tray = Indicator.Indicator.new('vpn-killswitch', 'vpn-killswitch-setup', Indicator.IndicatorCategory.SYSTEM_SERVICES)
            self.tray.set_status(Indicator.IndicatorStatus.ACTIVE)
            self.tray.set_title(NAME)
            self.build_menu()
        GLib.timeout_add(2000, self.poll)

    @staticmethod
    def set_direction():
        Gtk.Widget.set_default_direction(Gtk.TextDirection.RTL if lang == 'fa' else Gtk.TextDirection.LTR)

    def build_menu(self):
        menu = Gtk.Menu()
        for key, fn in (('m_open', lambda *_: self.show_window()), ('m_block', lambda *_: self.send('block')),
                        ('m_unlock', lambda *_: self.send('unlock')), ('m_resume', lambda *_: self.send('resume')),
                        ('b_checkupd', lambda *_: self.open_support())):
            item = Gtk.MenuItem(label=T(key))
            item.connect('activate', fn)
            menu.append(item)
        menu.show_all()
        self.tray.set_menu(menu)

    def set_lang(self, box):
        global lang
        code = box.get_active_id()
        if not code or code == lang:
            return
        kept = self.read_form() if self.loaded else None    # do not lose what was typed but not saved
        lang = code
        save_lang(code)
        self.set_direction()
        if self.tray:
            self.build_menu()

        def rebuild():
            old, pos = self.win, self.win.get_position()
            self.hold()                  # the app must not quit while no window is open
            self.win = None
            old.destroy()
            self.build()
            self.win.move(*pos)

            def loaded(st, err):
                self.load(st, err)
                if kept and st and self.win:
                    self.write_form(kept)
            self.call(loaded, 'status')
            self.win.show_all()
            self.win.present()
            self.release()
        GLib.idle_add(rebuild)

    def on_command_line(self, _, cl):
        if '--background' in cl.get_arguments()[1:]:
            if not getattr(self, 'held', False):
                self.held = True
                self.hold()              # keep running to show notifications
        else:
            self.show_window()
        self.poll()
        return 0

    # --- talking to the service (never blocks the window)
    def call(self, done, cmd, **kw):
        def work():
            try:
                res, err = ks.ask(cmd, **kw), None
            except Exception as e:
                res, err = None, error_of(e)
            GLib.idle_add(done, res, err)
        threading.Thread(target=work, daemon=True).start()

    def poll(self):
        if not self.polling:
            self.polling = True
            self.call(self.on_status, 'status')
        return True

    def on_status(self, st, err):
        self.polling = False
        self.update(st, err)

    def send(self, cmd, **kw):
        self.call(self.on_done, cmd, **kw)

    def on_done(self, st, err):
        if err:
            self.error(err)
        else:
            self.update(st, None)

    def error(self, text):
        d = Gtk.MessageDialog(transient_for=self.win, modal=True, message_type=Gtk.MessageType.WARNING,
                              buttons=Gtk.ButtonsType.NONE, text=text, title=NAME)
        d.add_button(T('ok'), Gtk.ResponseType.OK)
        d.run()
        d.destroy()

    def notify(self, title, text, urgent=False):
        n = Gio.Notification.new(title)
        n.set_body(text)
        n.set_icon(Gio.ThemedIcon.new('vpn-killswitch'))
        if urgent:
            n.set_priority(Gio.NotificationPriority.URGENT)
        self.send_notification('state', n)

    def update(self, st, err):
        key = st['mode'] if st else 'none'
        if self.last is not None and key != self.last and st:
            if key == 'blocked':
                self.notify(T('n_blocked'), reason_of(st), True)
            elif key == 'connected':
                self.notify(T('n_open'), T('n_open_x', st['ip']))
            elif key == 'paused':
                self.notify(T('n_paused'), T('n_paused_x'))
        if key != 'starting':            # a short check is not worth a notification
            self.last = key
        if st:
            u = st['update']
            if u['state'] == 'new' and u['version'] != self.told:
                self.notify(T('n_newver'), self.update_text(u))
                self.told = u['version']
            if self.version and st['version'] != self.version:
                self.notify(T('n_updated', st['version']), '')
            self.version = st['version']
        if self.tray:
            self.tray.set_icon_full('vpn-killswitch-' + (key if st else 'setup'), NAME)
        if self.win:
            self.fill_status(st, err)

    def open_support(self):
        self.page = 'support'
        self.show_window()
        self.go('support')
        self.send('update-check')

    @staticmethod
    def update_text(u):
        if u['state'] == 'new':
            patch = u['version'].split('.')[:2] == ks.VERSION.split('.')[:2]
            return T('u_patch' if patch else 'u_new', u['version'])
        if u['state'] == 'failed':
            return T('u_failed', u['error'])
        return T('u_' + u['state'])

    def open_url(self, path=''):
        try:
            Gtk.show_uri_on_window(self.win, ks.PROJECT['github'] + path, int(time.time()))
        except GLib.Error as e:
            self.error(e.message)

    # --- window
    def show_window(self):
        if not self.win:
            self.build()
            self.call(self.load, 'status')
        self.win.show_all()
        self.win.present()

    def closed(self, w):
        if w is self.win:
            self.win = None
            self.loaded = False

    def build(self):
        self.loaded = False
        w = self.win = Gtk.ApplicationWindow(application=self, title=NAME, resizable=False, icon_name='vpn-killswitch')
        w.connect('destroy', self.closed)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14, margin=16)
        w.add(box)

        w.get_style_context().add_class('ks-page')
        top = Gtk.Box(spacing=10)
        self.back = Gtk.Button(label=T('b_back'), no_show_all=True)
        self.back.connect('clicked', lambda _: self.go('home'))
        self.title = Gtk.Label(xalign=0, no_show_all=True)
        self.title.set_markup('<b>%s</b>' % NAME)
        self.stack = Gtk.Stack(vhomogeneous=False)
        self.tabs = Gtk.Box(no_show_all=True)
        self.tabs.get_style_context().add_class('linked')
        self.gear = Gtk.Button(relief=Gtk.ReliefStyle.NONE, no_show_all=True)
        self.gear_img = Gtk.Image()
        self.gear.add(self.gear_img)
        self.gear.get_accessible().set_name(T('g_settings'))
        self.gear.connect('clicked', lambda _: self.go('support' if self.has_update else 'settings'))
        self.has_update = False
        choose = Gtk.ComboBoxText(valign=Gtk.Align.CENTER, tooltip_text=T('language'))
        for code, name in LANG['names'].items():
            choose.append(code, name)
        choose.set_active_id(lang)
        choose.connect('changed', self.set_lang)
        for x in (self.back, self.title, self.tabs):
            top.pack_start(x, False, False, 0)
        top.pack_end(self.gear, False, False, 0)
        top.pack_end(choose, False, False, 0)
        box.pack_start(top, False, False, 0)
        box.pack_start(self.stack, True, True, 0)
        outer, self.pages, self.tab = box, {}, {}
        for name, key in (('home', ''), ('settings', 'g_settings'), ('status', 'g_details'), ('support', 't_support')):
            self.pages[name] = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            self.stack.add_named(self.pages[name], name)
            if key:
                b = self.tab[name] = Gtk.ToggleButton(label=T(key))
                b.connect('clicked', lambda _, n=name: self.go(n))
                b.show()
                self.tabs.pack_start(b, False, False, 0)
        self.build_home(self.pages['home'])
        box = self.pages['status']
        self.state = Gtk.Label(xalign=0, wrap=True, max_width_chars=60)
        box.pack_start(self.state, False, False, 0)
        self.reason = Gtk.Label(xalign=0, wrap=True, max_width_chars=70)
        box.pack_start(self.reason, False, False, 0)
        grid = Gtk.Grid(column_spacing=16, row_spacing=5)
        self.val = {}
        for i, key in enumerate(('f_ip', 'f_allowed', 'f_route', 'f_tz')):
            cap = Gtk.Label(label=T(key), xalign=0)
            cap.get_style_context().add_class('dim-label')
            v = self.val[key] = Gtk.Label(label='-', xalign=0, selectable=True, can_focus=False, ellipsize=Pango.EllipsizeMode.END, max_width_chars=60)
            grid.attach(cap, 0, i, 1, 1)
            grid.attach(v, 1, i, 1, 1)
        box.pack_start(grid, False, False, 0)

        row = Gtk.Box(spacing=8, homogeneous=True)
        self.btn = {}
        for cmd in ('unlock', 'resume'):
            b = self.btn[cmd] = Gtk.Button(label=T('m_' + cmd))
            b.connect('clicked', lambda _, c=cmd: self.send(c))
            row.pack_start(b, True, True, 0)
        box.pack_start(row, False, False, 0)
        box = self.pages['settings']

        cols = Gtk.Box(spacing=16, homogeneous=True)
        self.servers = self.text_area(cols, T('l_servers'))
        self.ips = self.text_area(cols, T('l_ips'))
        box.pack_start(cols, False, False, 0)
        add = Gtk.Button(label=T('b_addip'), halign=Gtk.Align.START)
        add.connect('clicked', lambda _: self.call(self.add_ip, 'current-ip'))
        box.pack_start(add, False, False, 0)

        cols = Gtk.Box(spacing=16, homogeneous=True)
        v = self.labelled(cols, T('l_ports'))
        self.ports = Gtk.Entry(placeholder_text=T('l_ports_hint'))
        self.ports.set_direction(Gtk.TextDirection.LTR)
        v.pack_start(self.ports, False, False, 0)
        v = self.labelled(cols, T('l_iface'))
        self.iface = Gtk.ComboBoxText()
        v.pack_start(self.iface, False, False, 0)
        box.pack_start(cols, False, False, 0)

        grid = Gtk.Grid(column_spacing=16, row_spacing=4)
        self.checks = {}
        for i, key in enumerate(CHECKS):
            c = self.checks[key] = Gtk.CheckButton(label=T('c_' + key))
            if key == 'AlwaysOn':
                c.set_tooltip_text(T('c_AlwaysOn_tip'))
            grid.attach(c, i // 4, i % 4, 1, 1)
        box.pack_start(grid, False, False, 0)

        row = Gtk.Box(spacing=8, halign=Gtk.Align.END)
        undo = Gtk.Button(label=T('b_undo'))
        undo.connect('clicked', lambda _: self.call(self.load, 'status'))
        self.save_btn = Gtk.Button(label=T('b_save'))
        self.save_btn.get_style_context().add_class('suggested-action')
        self.save_btn.connect('clicked', self.save)
        row.pack_start(undo, False, False, 0)
        row.pack_start(self.save_btn, False, False, 0)
        box.pack_start(row, False, False, 0)
        self.save_btn.set_sensitive(False)   # until the settings are loaded
        self.build_support(self.pages['support'])
        outer.show_all()
        self.go(self.page)
        self.fill_status(None, T('connecting'))

    def go(self, name):
        if self.switching:               # set_active() below also sends "clicked"
            return
        self.switching = True
        self.page = name
        self.stack.set_visible_child_name(name)
        home = name == 'home'
        self.title.set_visible(home)
        self.gear.set_visible(home)
        if home:
            self.gear_img.show()
        self.back.set_visible(not home)
        self.tabs.set_visible(not home)
        for n, b in self.tab.items():
            if b.get_active() != (n == name):
                b.set_active(n == name)
        self.switching = False

    # --- home: one big button, the route of the traffic, and three facts
    def build_home(self, page):
        route = Gtk.Box(halign=Gtk.Align.CENTER, margin_top=4)
        route.set_direction(Gtk.TextDirection.LTR)

        def node(img, text):
            b = Gtk.Box(valign=Gtk.Align.CENTER)
            b.get_style_context().add_class('ks-node')
            i = Gtk.Image.new_from_file('%s/%s.png' % (IMG, img))
            i.get_accessible().set_name(text)
            b.pack_start(i, True, True, 0)
            return b

        def line():
            b = Gtk.Box(valign=Gtk.Align.CENTER)
            b.get_style_context().add_class('ks-line')
            return b
        self.main = Gtk.Button()
        self.main.get_style_context().add_class('ks-main')
        inner = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2, valign=Gtk.Align.CENTER)
        self.main_img = Gtk.Image()
        self.main_text = Gtk.Label(wrap=True, max_width_chars=12, justify=Gtk.Justification.CENTER)
        inner.pack_start(self.main_img, False, False, 0)
        inner.pack_start(self.main_text, False, False, 0)
        self.main.add(inner)
        self.main.connect('clicked', self.main_clicked)
        self.wire = line(), line()
        for x in (node('pc', NAME), self.wire[0], self.main, self.wire[1], node('globe', 'Internet')):
            route.pack_start(x, False, False, 0)
        page.pack_start(route, False, False, 0)
        self.head = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=40)
        self.head.get_style_context().add_class('ks-head')
        self.detail = Gtk.Label(wrap=True, justify=Gtk.Justification.CENTER, max_width_chars=70)
        self.detail.get_style_context().add_class('ks-detail')
        texts = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=2)
        texts.pack_start(self.head, False, False, 0)
        texts.pack_start(self.detail, False, False, 0)
        page.pack_start(texts, False, False, 0)
        row = Gtk.Box(spacing=12, homogeneous=True)
        self.tile = {}
        for key in ('f_ip', 'f_tz', 'f_route'):
            t = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=3)
            t.get_style_context().add_class('ks-tile')
            line1 = Gtk.Box(spacing=8)
            parts = []
            for cls, text in (('name', T(key)), ('note', ''), ('value', '-')):
                lb = Gtk.Label(label=text, xalign=0, ellipsize=Pango.EllipsizeMode.END if cls == 'value' else Pango.EllipsizeMode.NONE)
                lb.get_style_context().add_class(cls)
                parts.append(lb)
            line1.pack_start(parts[0], False, False, 0)
            line1.pack_end(parts[1], False, False, 0)
            t.pack_start(line1, False, False, 0)
            t.pack_start(parts[2], False, False, 0)
            t.set_size_request(224, -1)
            self.tile[key] = (t, parts[1], parts[2])
            row.pack_start(t, True, True, 0)
        page.pack_start(row, False, False, 0)
        row = Gtk.Box(spacing=16)
        self.check_text = Gtk.Label(xalign=0, wrap=True, max_width_chars=48)
        self.check_text.get_style_context().add_class('ks-quiet')
        self.check_btn = Gtk.Button(label=T('b_check'), valign=Gtk.Align.CENTER)
        self.check_btn.get_style_context().add_class('ks-check')
        self.check_btn.connect('clicked', lambda _: self.run_check())
        row.pack_start(self.check_text, True, True, 0)
        row.pack_end(self.check_btn, False, False, 0)
        page.pack_start(row, False, False, 0)

    def run_check(self):
        self.send('check')
        for ms in (600, 1200, 2500, 4000):       # show the steps sooner than the normal refresh
            GLib.timeout_add(ms, lambda: self.poll() and False)

    def main_clicked(self, _):
        st = self.shown
        if not st:
            return
        if st['mode'] == 'setup':
            self.go('settings')
        elif st['mode'] == 'paused' or st['manual'] or st['reason_key'] == 'r_back':
            self.send('resume')
        elif st['mode'] == 'connected':
            self.send('block')
        else:
            self.run_check()

    @staticmethod
    def style(widget, names, active):
        c = widget.get_style_context()
        for n in names:
            (c.add_class if n in active else c.remove_class)(n)

    def set_tile(self, key, value, note='', look=''):
        t, n, v = self.tile[key]
        v.set_text(value)
        n.set_text(T(note) if note else '')
        self.style(t, ('good', 'bad', 'busy'), (look,))

    def fill_home(self, st, err):
        self.shown = st
        mode = st['mode'] if st else 'none'
        country = st['location'].split(', ')[-1] if st and st['location'] else ''
        if not st:
            look, img, press, head, text = 'blocked', 'x', 'p_wait', T('st_none'), err or ''
        elif mode == 'setup':
            look, img, press, head, text = '', 'wait', 'p_setup', T('h_setup'), T('s_linux')
        elif mode == 'paused':
            look, img, press, head, text = 'paused', 'pause', 'p_resume', T('h_paused'), T('h_paused_x')
        elif st['manual']:
            look, img, press, head, text = 'blocked', 'x', 'p_open', T('st_blocked'), T('h_manual_x')
        elif mode == 'connected':
            look, img, press, head = 'connected', 'ok', 'p_block', T('h_on')
            text = T('h_on_x', country) if country else T('h_on_0')
        elif mode == 'blocked':
            back = st['reason_key'] == 'r_back'
            look, img, press, head = 'blocked', 'x', 'p_open' if back else 'p_wait', T('st_blocked')
            text = reason_of(st) + ('' if back else '\n' + T('n_reconnect'))
        else:
            look, img, press, head, text = '', 'wait', 'k_wait', T('st_starting'), ''
        self.style(self.main, ('connected', 'blocked'), (look,))
        self.main_img.set_from_file('%s/%s.png' % (IMG, img))
        self.main_text.set_text(T(press))
        self.main.get_accessible().set_name('%s. %s' % (T(press), head))
        self.main.set_sensitive(bool(st))
        flows = look in ('connected', 'paused')
        names = ('connected', 'blocked', 'paused', 'closed', 'moving')
        self.style(self.wire[0], names, (look or 'closed', 'moving' if flows else ''))
        self.style(self.wire[1], names, (look, 'moving') if flows else ('closed',))
        self.head.set_markup('<span foreground="%s">%s</span>' % (TONES.get(look, '#55636d'), GLib.markup_escape_text(head)))
        self.detail.set_text(text)
        if not st:
            for k in self.tile:
                self.set_tile(k, '-')
            self.check_text.set_text('')
            self.check_btn.set_sensitive(False)
            return
        check, ip = st['check'], st['ip']
        busy = check['result'] in ('c1_ip', 'geo')
        on = mode == 'connected'
        if check['result'] == 'c1_ip':
            self.set_tile('f_ip', ip or '-', 'k_wait', 'busy')
        elif mode in ('paused', 'setup') or st['manual'] or not ip:
            self.set_tile('f_ip', ip if ip and not st['manual'] else '-')
        elif ip in st['allowed']:
            self.set_tile('f_ip', ip, 'k_allowed', 'good')
        else:
            self.set_tile('f_ip', ip, 'k_notallowed', 'bad')
        zone, want = st['timezone'], st['expected_timezone']
        city = zone.split('/')[-1].replace('_', ' ') or '-'
        if on and st['config']['SyncTimeZone']:
            note = ('k_wait', 'busy') if check['result'] == 'geo' else ('', '') if check['result'] == 'c1_ip' or not want else \
                   ('k_match', 'good') if zone == want else ('k_wrong', 'bad')
        else:
            note = ('k_own', '')
        self.set_tile('f_tz', city, *note)
        self.set_tile('f_route', st['route'] or '-', *(('k_vpn', 'good') if st['route_is_tunnel'] else ('k_novpn', 'bad')) if st['route'] else ('', ''))
        res = check['result']
        stale = check['age'] > 60 or (res in ('c1_okl', 'c1_fixedl') and not (on and zone == want))
        if busy:
            self.check_text.set_text(T('c1_ip'))
        elif res and not stale:
            self.check_text.set_text(T(res, check['ip']) if res == 'c1_badip' else T(res))
        else:
            self.check_text.set_text('')
        self.check_btn.set_sensitive(not busy and mode != 'setup')

    @staticmethod
    def group(parent, title):
        frame = Gtk.Frame(label=title)
        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=8, margin=12)
        frame.add(box)
        parent.pack_start(frame, False, False, 0)
        return box

    @staticmethod
    def row(parent, *buttons):
        row = Gtk.Box(spacing=8)
        out = []
        for key, fn in buttons:
            b = Gtk.Button(label=T(key))
            b.connect('clicked', fn)
            row.pack_start(b, False, False, 0)
            out.append(b)
        parent.pack_start(row, False, False, 0)
        return out

    def build_support(self, page):
        box = self.group(page, T('g_update'))
        line = Gtk.Box(spacing=16)
        line.pack_start(Gtk.Label(label=T('u_version', ks.VERSION), xalign=0), False, False, 0)
        self.upd_last = Gtk.Label(xalign=1)
        self.upd_last.get_style_context().add_class('dim-label')
        line.pack_end(self.upd_last, False, False, 0)
        box.pack_start(line, False, False, 0)
        self.upd_state = Gtk.Label(xalign=0, wrap=True, max_width_chars=60)
        box.pack_start(self.upd_state, False, False, 0)
        self.upd_notes = Gtk.Label(xalign=0, wrap=True, max_width_chars=70, selectable=True, can_focus=False, no_show_all=True)
        self.upd_notes.set_direction(Gtk.TextDirection.LTR)
        box.pack_start(self.upd_notes, False, False, 0)
        self.upd_checks = {}
        for key in ('CheckUpdates', 'AutoInstallUpdates'):
            c = self.upd_checks[key] = Gtk.CheckButton(label=T('c_' + key))
            c.connect('toggled', self.set_update_option, key)
            box.pack_start(c, False, False, 0)
        self.upd_checks['AutoInstallUpdates'].set_sensitive(bool(ks.PROJECT['key']))
        self.upd_btn = self.row(box, ('b_checkupd', lambda _: self.send('update-check')), ('b_install', lambda _: self.send('update-install')),
                                ('b_download', lambda _: self.open_url('/releases/latest')))
        self.upd_btn[1].get_style_context().add_class('suggested-action')

        box = self.group(page, T('g_project'))
        box.pack_start(Gtk.Label(label=T('p_text'), xalign=0), False, False, 0)
        self.project_btn = self.row(box, ('b_project', lambda _: self.open_url()), ('b_bug', lambda _: self.open_url('/issues')))

        self.copy_btn = []
        if ks.PROJECT['donate']:             # hidden while project.json has no address
            box = self.group(page, T('g_donate'))
            box.pack_start(Gtk.Label(label=T('d_text'), xalign=0, wrap=True), False, False, 0)
            for d in ks.PROJECT['donate']:
                line = Gtk.Box(spacing=8)
                line.pack_start(Gtk.Label(label=d['name']), False, False, 0)
                e = Gtk.Entry(text=d['address'], editable=False, width_chars=44)
                e.set_direction(Gtk.TextDirection.LTR)
                line.pack_start(e, True, True, 0)
                b = Gtk.Button(label=T('b_copy'))
                b.connect('clicked', self.copy, d['address'])
                self.copy_btn.append(b)
                line.pack_start(b, False, False, 0)
                box.pack_start(line, False, False, 0)
            w = Gtk.Label(label=T('d_warn'), xalign=0, wrap=True, max_width_chars=70)
            w.get_style_context().add_class('dim-label')
            box.pack_start(w, False, False, 0)

    @staticmethod
    def copy(button, text):
        Gtk.Clipboard.get(Gdk.SELECTION_CLIPBOARD).set_text(text, -1)
        button.set_label(T('d_copied'))

    def set_update_option(self, check, key):
        if self.loaded:
            self.call(lambda st, err: self.error(err) if err else None, 'set', config={key: check.get_active()})

    def fill_support(self, st):
        u = st['update']
        self.upd_last.set_text(T('u_last', time.strftime('%Y-%m-%d %H:%M', time.localtime(u['last'])) if u['last'] else '-'))
        bad, good = ('failed', 'badsig', 'badfile', 'needvpn'), ('new', 'latest')
        color = COLOR['blocked' if u['state'] in bad else 'connected' if u['state'] in good else 'paused']
        self.upd_state.set_markup('<b><span foreground="%s">%s</span></b>' % (color, GLib.markup_escape_text(self.update_text(u))))
        self.upd_notes.set_text(u['notes'])
        self.upd_notes.set_visible(bool(u['notes']))
        busy = u['state'] in ('checking', 'download', 'install')
        self.upd_btn[0].set_sensitive(not busy)
        self.upd_btn[1].set_sensitive(not busy and u['can_install'])
        self.has_update = bool(u['version'])
        self.tab['support'].set_label(T('t_support') + (' (1)' if u['version'] else ''))
        self.gear_img.set_from_file('%s/%s.png' % (IMG, 'gear-dot' if u['version'] else 'gear'))

    def labelled(self, parent, text):
        v = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=4)
        v.pack_start(Gtk.Label(label=text, xalign=0), False, False, 0)
        parent.pack_start(v, True, True, 0)
        return v

    def text_area(self, parent, text):
        v = self.labelled(parent, text)
        sw = Gtk.ScrolledWindow(shadow_type=Gtk.ShadowType.IN, min_content_height=72)
        sw.set_direction(Gtk.TextDirection.LTR)          # addresses are always left-to-right
        tv = Gtk.TextView(monospace=True, accepts_tab=False, left_margin=6, top_margin=4)
        sw.add(tv)
        v.pack_start(sw, True, True, 0)
        return tv.get_buffer()

    def lines(self, buf):
        t = buf.get_text(buf.get_start_iter(), buf.get_end_iter(), False)
        return [x.strip() for x in t.split('\n') if x.strip()]

    def fill_status(self, st, err):
        self.fill_home(st, err)
        key = st['mode'] if st else 'none'
        if st and st['manual']:
            text = T('st_blocked_manual')
        else:
            text = T('st_' + key)
        self.state.set_markup('<span size="x-large" weight="bold" foreground="%s">%s</span>' % (
            COLOR.get(key, COLOR['blocked']), GLib.markup_escape_text(text)))
        reason = err or reason_of(st)
        if st and st['manual']:
            reason = T('n_resume')
        elif st and key == 'setup':
            reason = T('s_linux')
        self.reason.set_text(reason or '')
        self.reason.set_no_show_all(not reason)
        self.reason.set_visible(bool(reason))
        for b in self.btn.values():
            b.set_sensitive(bool(st) and key != 'setup')
        if not st:
            return
        self.fill_support(st)
        ip = st['ip']
        self.val['f_ip'].set_text(('\u200e%s   (%s)' % (ip, st['location']) if st['location'] else ip) if ip else '-')
        self.val['f_allowed'].set_text('\u200e' + ', '.join(st['allowed']) if st['allowed'] else T('none'))
        self.val['f_route'].set_text(T('v_viavpn' if st['route_is_tunnel'] else 'v_notvpn', st['route']) if st['route'] else T('v_noroute'))
        tz, orig = st['timezone'], st['original_timezone']
        self.val['f_tz'].set_text(T('v_normally', tz, orig) if orig and orig != tz else tz)
        if key != 'setup':
            self.btn['unlock'].set_sensitive(key != 'paused')
            self.btn['resume'].set_sensitive(key == 'paused' or st['hold'])

    def load(self, st, err):
        if not self.win:
            return
        self.fill_status(st, err)
        if not st:
            return
        if st['mode'] == 'setup' and self.page == 'home':
            self.go('settings')
        c = st['config']
        self.iface.remove_all()
        self.iface.append('', T('auto_detect'))
        for n in sorted(set(st['interfaces']) | ({c['VpnInterface']} if c['VpnInterface'] else set())):
            self.iface.append(n, n)
        self.write_form(dict(c, Autostart=st['autostart']))
        self.loaded = False                  # filling the boxes is not a change by the user
        for key, b in self.upd_checks.items():
            b.set_active(c[key])
        self.loaded = True
        self.save_btn.set_sensitive(True)

    def read_form(self):
        c = {k: b.get_active() for k, b in self.checks.items()}
        c.update(VpnServers=self.lines(self.servers), AllowedPublicIPs=self.lines(self.ips),
                 VpnServerPorts=self.ports.get_text(), VpnInterface=self.iface.get_active_id() or '')
        return c

    def write_form(self, c):
        self.servers.set_text('\n'.join(c['VpnServers']))
        self.ips.set_text('\n'.join(c['AllowedPublicIPs']))
        self.ports.set_text(c['VpnServerPorts'])
        self.iface.set_active_id(c['VpnInterface'])
        for key, b in self.checks.items():
            b.set_active(c[key])

    def add_ip(self, res, err):
        if err:
            self.error(err)
        elif self.win and res['ip'] not in self.lines(self.servers) + self.lines(self.ips):
            self.servers.set_text('\n'.join(self.lines(self.servers) + [res['ip']]))

    def save(self, _):
        c = self.read_form()
        want = c.pop('Autostart')
        if not (c['VpnServers'] or c['AllowedPublicIPs']):
            self.error(T('e_empty'))
            return

        def saved(st, err):
            if err:
                self.error(err)
                return
            self.load(st, None)
            if want != st['autostart'] and self.win:
                self.checks['Autostart'].set_active(want)
                self.call(lambda s, e: self.error(T('e_autostart', e)) if e else None, 'autostart', on=want)
        self.call(saved, 'set', config=c)


if __name__ == '__main__':
    sys.exit(Panel().run(sys.argv))
