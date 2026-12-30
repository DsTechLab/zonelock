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
        self.page = 'status'
        self.told = self.version = None
        self.connect('startup', self.on_startup)
        self.connect('command-line', self.on_command_line)

    # --- life cycle
    def on_startup(self, _):
        global lang
        lang = load_lang()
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
        self.stack.set_visible_child_name('support')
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

        top = Gtk.Box(spacing=16)
        self.state = Gtk.Label(xalign=0, wrap=True, max_width_chars=42)
        top.pack_start(self.state, True, True, 0)
        choose = Gtk.ComboBoxText(valign=Gtk.Align.START, tooltip_text=T('language'))
        for code, name in LANG['names'].items():
            choose.append(code, name)
        choose.set_active_id(lang)
        choose.connect('changed', self.set_lang)
        top.pack_end(choose, False, False, 0)
        box.pack_start(top, False, False, 0)
        self.reason = Gtk.Label(xalign=0, wrap=True, max_width_chars=70)
        box.pack_start(self.reason, False, False, 0)
        self.stack = Gtk.Stack(vhomogeneous=False)
        switch = Gtk.StackSwitcher(stack=self.stack, halign=Gtk.Align.CENTER)
        box.pack_start(switch, False, False, 0)
        box.pack_start(self.stack, True, True, 0)
        outer, self.pages = box, {}
        for name, key in (('status', 'g_status'), ('settings', 'g_settings'), ('support', 't_support')):
            self.pages[name] = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=14)
            self.stack.add_titled(self.pages[name], name, T(key))
        box = self.pages['status']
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
        for cmd in ('block', 'unlock', 'resume'):
            b = self.btn[cmd] = Gtk.Button(label=T('m_' + cmd))
            b.connect('clicked', lambda _, c=cmd: self.send(c))
            row.pack_start(b, True, True, 0)
        self.btn['block'].get_style_context().add_class('destructive-action')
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
        self.stack.set_visible_child_name(self.page)
        self.stack.connect('notify::visible-child-name', lambda st, _: setattr(self, 'page', st.get_visible_child_name() or self.page))
        self.fill_status(None, T('connecting'))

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
        self.stack.child_set_property(self.pages['support'], 'title', T('t_support') + (' (1)' if u['version'] else ''))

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
            self.btn['block'].set_sensitive(not st['manual'])
            self.btn['unlock'].set_sensitive(key != 'paused')
            self.btn['resume'].set_sensitive(key == 'paused' or st['hold'])

    def load(self, st, err):
        if not self.win:
            return
        self.fill_status(st, err)
        if not st:
            return
        if st['mode'] == 'setup' and self.page == 'status':
            self.stack.set_visible_child_name('settings')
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
