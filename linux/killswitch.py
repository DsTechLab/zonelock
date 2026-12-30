#!/usr/bin/python3
"""VPN Kill Switch for Linux - background service and command line (Python 3.6+, standard library only).

nftables rules keep the internet closed unless traffic leaves through a VPN tunnel whose
public IP is on the allowed list. Settings: /etc/vpn-killswitch/config.json
"""
import collections
import grp
import hashlib
import http.client
import ipaddress
import json
import os
import pwd
import queue
import re
import signal
import socket
import ssl
import struct
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request

HERE = os.path.dirname(os.path.realpath(__file__))


def _project():
    base = HERE if os.path.exists(HERE + '/project.json') else HERE + '/../project'
    with open(base + '/project.json', encoding='utf-8') as f:
        info = json.load(f)
    try:
        with open(base + '/update-key.txt') as f:
            info['key'] = f.read().strip()
    except OSError:
        info['key'] = ''
    if not re.match(r'^https://github\.com/[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$', info.get('github', '')):
        info['github'] = ''
    info['donate'] = [d for d in info.get('donate', []) if d.get('address')]
    return info


PROJECT = _project()
VERSION = PROJECT['version']
UPDATE_SOURCE = os.environ.get('KS_UPDATE_SOURCE', PROJECT['github'])     # the variable is for tests only
UPDATE_DIR = os.environ.get('KS_UPDATE_DIR', '/var/lib/vpn-killswitch/updates')
CONFIG_PATH = os.environ.get('KS_CONFIG', '/etc/vpn-killswitch/config.json')
STATE_PATH = os.environ.get('KS_STATE', '/var/lib/vpn-killswitch/state.json')
RUN_DIR = os.environ.get('KS_RUN', '/run/vpn-killswitch')
SOCK_PATH = RUN_DIR + '/control.sock'
KEEP_FLAG = RUN_DIR + '/keep-rules'      # set by the package scripts so an upgrade does not open the internet
SERVICE = 'vpn-killswitch.service'
TABLE = 'vpn_killswitch'
MARK = 0x4b53                            # marks our own IP checks
PROBE_IP = '1.1.1.1'
ADMIN_GROUPS = ('sudo', 'wheel', 'admin')

DEFAULTS = collections.OrderedDict([
    ('VpnServers', []), ('AllowedPublicIPs', []), ('VpnServerPorts', ''), ('VpnInterface', ''),
    ('RouteCheckSeconds', 2), ('IpCheckSeconds', 8), ('FailuresBeforeKill', 3),
    ('AlwaysOn', True), ('AutoUnlockWhenVpnBack', True), ('BlockIPv6Leak', True), ('AllowLan', True),
    ('SyncTimeZone', True), ('DisableLocationServiceOnVpn', True), ('RestoreSettingsWhenDisconnected', True),
    ('CheckUpdates', True), ('AutoInstallUpdates', False),
])


class KsError(ValueError):
    """An error with a key from lang.json, so the control panel can translate it."""
    def __init__(self, key, text, *args):
        ValueError.__init__(self, text.format(*args))
        self.key, self.params = key, [str(a) for a in args]


REASONS = {'r_ip': 'Public IP {0} is not on the allowed list', 'r_noresp': 'No response from the internet (VPN down?)',
           'r_route': "VPN disconnected (traffic now goes through '{0}')", 'r_novpn': 'VPN is not connected',
           'r_manual': 'Blocked manually', 'r_back': 'VPN is back - use "resume" to open the internet'}


def log(msg):
    print(msg, flush=True)               # goes to the systemd journal, which adds the time


def run(*cmd, **kw):
    try:
        p = subprocess.run(cmd, input=kw.get('input'), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           universal_newlines=True, timeout=kw.get('timeout', 10))
        return p.returncode, p.stdout, p.stderr.strip()
    except (OSError, subprocess.TimeoutExpired) as e:
        return 127, '', str(e)


def read_json(path):
    try:
        with open(path, encoding='utf-8') as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except FileNotFoundError:
        return {}
    except (OSError, ValueError) as e:
        log('Cannot read %s: %s' % (path, e))
        return {}


def write_json(path, data):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    tmp = path + '.tmp'
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w', encoding='utf-8') as f:
        json.dump(data, f, indent=2)
        f.write('\n')
        f.flush()
        os.fsync(f.fileno())
    os.rename(tmp, path)


# ---------------------------------------------------------------- settings
def parse_ports(spec):
    out = []
    for tok in re.split(r'[,;\s]+', str(spec).strip()):
        if not tok:
            continue
        m = re.match(r'^(\d{1,5})(?:-(\d{1,5}))?$', tok)
        a, b = (int(m.group(1)), int(m.group(2) or m.group(1))) if m else (0, 0)
        if not 1 <= a <= b <= 65535:
            raise KsError('e_port', "Invalid port: '{0}'", tok)
        out.append((a, b))
    out.sort()
    merged = []
    for a, b in out:
        if merged and a <= merged[-1][1] + 1:
            merged[-1] = (merged[-1][0], max(b, merged[-1][1]))
        else:
            merged.append((a, b))
    return ['%d' % a if a == b else '%d-%d' % (a, b) for a, b in merged]


def host_of(entry):
    s = re.sub(r'^[A-Za-z][A-Za-z0-9+.-]*://', '', str(entry).strip())
    s = s.split('/')[0]
    if s.startswith('['):
        return s[1:].split(']')[0]
    if re.match(r'^[^:]+:\d+$', s):
        s = s.rsplit(':', 1)[0]
    return s


def as_ip(s):
    try:
        return ipaddress.ip_address(s)
    except ValueError:
        return None


def check_config(new):
    """Return a complete, valid configuration or raise ValueError."""
    c = collections.OrderedDict((k, new.get(k, v)) for k, v in DEFAULTS.items())
    for k in ('VpnServers', 'AllowedPublicIPs'):
        if isinstance(c[k], str):
            c[k] = [c[k]]
        if not isinstance(c[k], list):
            raise ValueError('%s must be a list' % k)
        c[k] = [str(x).strip() for x in c[k] if str(x).strip()]
    for s in c['VpnServers']:
        h = host_of(s)
        if not as_ip(h) and (re.match(r'^[\d.]+$', h) or not re.match(r'^(?=.{1,253}$)[A-Za-z0-9_]([A-Za-z0-9_-]*[A-Za-z0-9])?(\.[A-Za-z0-9_]([A-Za-z0-9_-]*[A-Za-z0-9])?)*$', h)):
            raise KsError('e_server', "Invalid server: '{0}'", s)
    for i in c['AllowedPublicIPs']:
        ip = as_ip(i)
        if not ip or ip.version != 4:
            raise KsError('e_ipv4', "Invalid IPv4 address: '{0}'", i)
    c['VpnServerPorts'] = ', '.join(parse_ports(c['VpnServerPorts']))
    c['VpnInterface'] = str(c['VpnInterface'] or '').strip()
    if c['VpnInterface'] and not re.match(r'^[A-Za-z0-9_.@-]{1,15}$', c['VpnInterface']):
        raise KsError('e_iface', "Invalid interface name: '{0}'", c['VpnInterface'])
    for k, lo, hi in (('RouteCheckSeconds', 1, 60), ('IpCheckSeconds', 3, 600), ('FailuresBeforeKill', 1, 20)):
        try:
            c[k] = int(c[k])
        except (TypeError, ValueError):
            raise ValueError('%s must be a number' % k)
        if not lo <= c[k] <= hi:
            raise ValueError('%s must be between %d and %d' % (k, lo, hi))
    for k, v in DEFAULTS.items():
        if isinstance(v, bool) and not isinstance(c[k], bool):
            raise ValueError('%s must be true or false' % k)
    return c


# ---------------------------------------------------------------- network helpers
def tunnels():
    """Tunnel interfaces that are not part of a bridge (tun/tap, WireGuard, ppp, ...)."""
    out = []
    base = '/sys/class/net'
    for name in sorted(os.listdir(base)):
        p = os.path.join(base, name)
        if name == 'lo' or os.path.exists(p + '/device') or os.path.exists(p + '/master'):
            continue
        try:
            with open(p + '/type') as f:
                kind = f.read().strip()
            with open(p + '/uevent') as f:
                ue = f.read()
        except OSError:
            continue
        # 65534 = no link layer (tun, wireguard), 512 = ppp
        if os.path.exists(p + '/tun_flags') or 'DEVTYPE=wireguard' in ue or kind in ('65534', '512'):
            out.append(name)
    return out


def ifindex(name):
    try:
        with open('/sys/class/net/%s/ifindex' % name) as f:
            return int(f.read())
    except (OSError, ValueError, TypeError):
        return None


def route_dev():
    rc, out, _ = run('ip', '-4', 'route', 'get', PROBE_IP)
    m = re.search(r'\bdev (\S+)', out) if rc == 0 else None
    return m.group(1) if m else None


def http_get(url, timeout=5):
    m = re.match(r'^(https?)://([^/]+)(/.*)$', url)
    scheme, host, path = m.groups()
    port = 443 if scheme == 'https' else 80
    err = None
    for fam, kind, proto, _, addr in socket.getaddrinfo(host, port, socket.AF_INET, socket.SOCK_STREAM):
        s = socket.socket(fam, kind, proto)
        try:
            s.settimeout(timeout)
            s.setsockopt(socket.SOL_SOCKET, 36, MARK)        # SO_MARK
            s.connect(addr)
            if scheme == 'https':
                s = ssl.create_default_context().wrap_socket(s, server_hostname=host)
            c = http.client.HTTPConnection(host, port, timeout=timeout)
            c.sock = s
            c.request('GET', path, headers={'User-Agent': 'curl/8.0', 'Connection': 'close'})
            r = c.getresponse()
            body = r.read(65536).decode('utf-8', 'replace')
            if r.status == 200:
                return body
            err = 'HTTP %d' % r.status
        except (OSError, http.client.HTTPException) as e:
            err = e
        finally:
            s.close()
    raise OSError(str(err))


def public_ip():
    # The first two need no DNS
    for url in ('https://1.1.1.1/cdn-cgi/trace', 'https://1.0.0.1/cdn-cgi/trace',
                'https://api.ipify.org/', 'https://checkip.amazonaws.com/'):
        try:
            t = http_get(url, 4)
            m = re.search(r'^ip=(\S+)$', t, re.M)
            ip = as_ip(m.group(1) if m else t.strip())
            if ip and ip.version == 4:
                return str(ip)
        except OSError:
            pass
    return ''


def geo_lookup(ip):
    try:
        j = json.loads(http_get('https://ipwho.is/' + ip, 6))
        if j.get('success'):
            return {'tz': j['timezone']['id'], 'label': '%s, %s' % (j.get('city'), j.get('country'))}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    try:
        j = json.loads(http_get('http://ip-api.com/json/%s?fields=status,country,city,timezone' % ip, 6))
        if j.get('status') == 'success':
            return {'tz': j['timezone'], 'label': '%s, %s' % (j.get('city'), j.get('country'))}
    except (OSError, ValueError, KeyError, TypeError):
        pass
    return None


def resolve(entries):
    ips, ok = [], True
    for e in entries:
        h = host_of(e)
        ip = as_ip(h)
        if ip:
            ips.append(str(ip))
            continue
        try:
            ips += [a[4][0] for a in socket.getaddrinfo(h, None, 0, socket.SOCK_STREAM)]
        except (OSError, UnicodeError):
            ok = False
    return sorted(set(ips)), ok


# ---------------------------------------------------------------- firewall
def build_rules(cfg, mode, vpn_if, tun_ifs, servers):
    """mode: open = VPN verified; locked = only IP checks may use the tunnel; full = manual block;
             v6 = VPN verified, only IPv6 outside the tunnel is blocked (AlwaysOn off)"""
    q = lambda names: '{ %s }' % ', '.join('"%s"' % n for n in names)
    r = ['oifname "lo" accept']
    if mode in ('open', 'v6') and vpn_if:
        r.append('oifname "%s" accept' % vpn_if)
    if mode == 'locked' and tun_ifs:
        r.append('oifname %s meta mark %d accept' % (q(tun_ifs), MARK))
        r.append('oifname %s udp dport 53 accept' % q(tun_ifs))
        r.append('oifname %s tcp dport 53 accept' % q(tun_ifs))
    # Answers to connections opened from outside, e.g. SSH into this machine
    r.append('ct direction reply ct state established,related accept')
    if mode == 'v6':
        r.append('meta nfproto ipv4 accept')
    r += ['ip daddr { 127.0.0.0/8, 169.254.0.0/16, 224.0.0.0/4, 255.255.255.255 } accept',
          'ip6 daddr { ::1, fe80::/10, ff00::/8 } accept',
          'udp sport 68 udp dport 67 accept', 'udp sport 546 udp dport 547 accept']
    if cfg['AllowLan']:
        r += ['ip daddr { 10.0.0.0/8, 172.16.0.0/12, 192.168.0.0/16, 100.64.0.0/10 } accept', 'ip6 daddr fc00::/7 accept']
    ports = parse_ports(cfg['VpnServerPorts'])
    for fam, ver in (('ip', 4), ('ip6', 6)):
        ips = [s for s in servers if as_ip(s).version == ver]
        if not ips:
            continue
        match = '%s daddr { %s }' % (fam, ', '.join(ips))
        if ports:
            for proto in ('tcp', 'udp'):
                r.append('%s %s dport { %s } accept' % (match, proto, ', '.join(ports)))
        else:
            r.append(match + ' accept')
    if mode == 'open' and not cfg['BlockIPv6Leak']:
        r.append('meta nfproto ipv6 accept')
    r.append('counter drop')
    body = '\n'.join('    ' + x for x in r)
    return ('table inet %s {\n  chain guard {\n%s\n  }\n'
            '  chain output {\n    type filter hook output priority 10; policy accept;\n    jump guard\n  }\n'
            '  chain forward {\n    type filter hook forward priority 10; policy accept;\n    jump guard\n  }\n}\n'
            % (TABLE, body))


def table_exists():
    return run('nft', 'list', 'table', 'inet', TABLE)[0] == 0


def load_rules(text):
    # Replaces the old rules in one step, so there is no moment without protection
    reset = 'table inet %s {\n}\ndelete table inet %s\n' % (TABLE, TABLE)
    rc, _, err = run('nft', '-f', '-', input=reset + (text or ''))
    if rc:
        raise RuntimeError(err or 'nft failed')


# ---------------------------------------------------------------- time zone / location service
def current_tz():
    rc, out, _ = run('timedatectl', 'show', '-p', 'Timezone', '--value')
    if rc == 0 and out.strip():
        return out.strip()
    try:
        return os.path.realpath('/etc/localtime').split('/zoneinfo/')[1]
    except IndexError:
        return ''


def set_tz(tz):
    if not re.match(r'^[A-Za-z0-9_+-]+(/[A-Za-z0-9_+-]+)*$', tz) or not os.path.exists('/usr/share/zoneinfo/' + tz):
        log('Unknown time zone: %s' % tz)
        return True
    rc, _, err = run('timedatectl', 'set-timezone', tz)
    if rc:
        log('Cannot set time zone: %s' % err)
    return rc == 0


def restore_geo(state):
    """Put the original settings back. Returns True when done."""
    if state.get('OrigTimeZone'):
        if not set_tz(state['OrigTimeZone']):
            return False
        log('Original time zone restored: %s' % state['OrigTimeZone'])
    state.pop('OrigTimeZone', None)
    if state.pop('GeoClueMasked', None):
        run('systemctl', 'unmask', '--runtime', 'geoclue.service')
    write_json(STATE_PATH, state)
    return True


# ---------------------------------------------------------------- updates
class HttpsOnly(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        if not newurl.startswith('https://') and UPDATE_SOURCE.startswith('https://'):
            raise OSError('The server sent an insecure address')
        return urllib.request.HTTPRedirectHandler.redirect_request(self, req, fp, code, msg, headers, newurl)


def download(url, limit):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), HttpsOnly)
    with opener.open(urllib.request.Request(url, headers={'User-Agent': 'vpn-killswitch'}), timeout=20) as r:
        data = r.read(limit + 1)
    if len(data) > limit:
        raise OSError('The answer is too large')
    return data


def signature_ok(data, sig, key_hex):
    """RSA PKCS#1 v1.5 with SHA-256, public exponent 65537."""
    n, size = int(key_hex, 16), len(key_hex) // 2
    if len(sig) != size or int.from_bytes(sig, 'big') >= n:
        return False
    digest = bytes.fromhex('3031300d060960864801650304020105000420') + hashlib.sha256(data).digest()
    want = b'\x00\x01' + b'\xff' * (size - len(digest) - 3) + b'\x00' + digest
    return pow(int.from_bytes(sig, 'big'), 65537, n).to_bytes(size, 'big') == want


def number(v):
    return tuple(int(x) for x in v.split('.'))


def package_kind():
    """Which package manager installed this copy."""
    if run('dpkg-query', '-S', HERE + '/killswitch.py')[0] == 0:
        return 'deb'
    if run('rpm', '-qf', HERE + '/killswitch.py')[0] == 0:
        return 'rpm'
    return ''


def check_update():
    """update.json comes from the newest GitHub release and must be signed with the key in update-key.txt."""
    out = {'state': 'failed', 'version': '', 'notes': '', 'signed': False, 'error': ''}
    base = UPDATE_SOURCE + '/releases/latest/download/update.json'
    try:
        try:
            data = download(base, 65536)
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return dict(out, state='none')
            raise
        if PROJECT['key']:
            try:
                sig = download(base + '.sig', 4096)
            except urllib.error.HTTPError as e:
                if e.code == 404:
                    return dict(out, state='badsig')
                raise
            if not signature_ok(data, sig, PROJECT['key']):
                return dict(out, state='badsig')
            out['signed'] = True
        info = json.loads(data.decode('utf-8'))
        kind = package_kind()
        f = info['files'][kind or 'deb']
        if not (re.match(r'^\d{1,5}\.\d{1,5}\.\d{1,5}$', info['version']) and re.match(r'^[A-Za-z0-9_-][A-Za-z0-9_.-]*\.(deb|rpm)$', f['name'])
                and re.match(r'^[0-9a-f]{64}$', f['sha256']) and 0 < int(f['size']) <= 100 * 1024 * 1024):
            raise ValueError('update.json is not valid')
        out.update(version=info['version'], notes=str(info.get('notes', '')), kind=kind, sha256=f['sha256'], size=int(f['size']),
                   url='%s/releases/download/v%s/%s' % (UPDATE_SOURCE, info['version'], f['name']))
        out['state'] = 'new' if number(info['version']) > number(VERSION) else 'latest'
    except (OSError, ValueError, KeyError, TypeError) as e:
        out['error'] = str(e)
    return out


def fetch_update(info):
    try:
        data = download(info['url'], info['size'])
        if len(data) != info['size'] or hashlib.sha256(data).hexdigest() != info['sha256']:
            return {'state': 'badfile'}
        os.makedirs(UPDATE_DIR, mode=0o755, exist_ok=True)
        path = '%s/vpn-killswitch.%s' % (UPDATE_DIR, info['kind'])
        with open(path, 'wb') as f:
            f.write(data)
        return {'state': 'ready', 'path': path}
    except OSError as e:
        return {'state': 'failed', 'error': 'The download is too large' if 'too large' in str(e) else str(e)}


def install_package(info, path):
    """Runs outside this service, because the package restarts it. The rules stay in place meanwhile."""
    if info['kind'] == 'deb':
        cmd = ['apt-get', 'install', '-y', '-o', 'DPkg::Lock::Timeout=300', '-o', 'Dpkg::Options::=--force-confold', path]
    else:
        cmd = ['rpm', '-U', '--nosignature', path]       # our own signature was checked before
    rc, _, err = run('systemd-run', '--collect', '--unit=vpn-killswitch-update', '--setenv=DEBIAN_FRONTEND=noninteractive', *cmd, timeout=20)
    if rc:
        raise OSError(err or 'systemd-run failed')


# ---------------------------------------------------------------- service
class Daemon:
    def __init__(self):
        self.state = read_json(STATE_PATH)
        self.cfg = None
        self.mode = 'starting'           # starting | connected | blocked | paused | setup
        self.reason = self.reason_key = ''
        self.reason_args = []
        self.ip = ''
        self.vpn_if = None
        self.vpn_index = None
        self.dev = None
        self.tuns = []
        self.servers = []
        self.hold = False                # stay blocked until "resume"
        self.manual = False
        self.fail = 0
        self.last_ip = self.last_resolve = 0
        self.jobs = set()
        self.results = queue.Queue()
        self.rules = None
        self.geo = {}
        self.geo_ip = None
        self.geo_retry = self.restore_retry = 0
        self.check = {'result': '', 'ip': '', 'at': 0}
        self.upd = {'state': 'idle'}
        self.upd_info = None
        self.upd_try = -1e9
        self.upd_deadline = 0
        self.stopping = False
        self.epoch = 0                   # results from before a change are ignored
        try:
            self.cfg = check_config(read_json(CONFIG_PATH))
        except ValueError as e:
            log('config.json is invalid (%s)' % e)
            if self.state.get('LastGoodConfig'):
                self.cfg = check_config(self.state['LastGoodConfig'])
                log('Using the last valid settings')
        self.servers = [s for s in self.state.get('ServerIPs', []) if as_ip(s)]
        self.apply_config()

    # --- helpers
    def save(self):
        write_json(STATE_PATH, self.state)

    def configured(self):
        return bool(self.cfg and (self.cfg['VpnServers'] or self.cfg['AllowedPublicIPs']))

    def allowed(self):
        return sorted(set(s for s in self.servers if as_ip(s).version == 4) | set(self.cfg['AllowedPublicIPs'])) if self.cfg else []

    def background(self, name, fn, *args):
        if name in self.jobs:
            return
        self.jobs.add(name)
        epoch = self.epoch

        def work():
            try:
                res = fn(*args)
            except Exception as e:       # never lose a job slot
                log('%s failed: %s' % (name, e))
                res = None
            self.results.put((name, epoch, args, res))
        threading.Thread(target=work, daemon=True).start()

    def apply_config(self):
        self.epoch += 1
        if self.cfg is None:
            self.cfg = check_config({})
        literal = [str(as_ip(host_of(s))) for s in self.cfg['VpnServers'] if as_ip(host_of(s))]
        if len(literal) == len(self.cfg['VpnServers']):
            self.servers = sorted(set(literal))          # no names: nothing old may remain
        else:
            self.servers = sorted(set(self.servers) | set(literal))
        self.last_resolve = self.last_ip = 0
        if not self.configured():
            self.mode = 'setup'
        elif self.mode in ('setup', 'connected'):
            self.mode = 'starting'

    # --- transitions
    def set_reason(self, key='', *args):
        self.reason_key, self.reason_args = key, [str(a) for a in args]
        self.reason = REASONS[key].format(*args) if key else ''

    def block(self, key, *args):
        reason = REASONS[key].format(*args)
        if self.mode == 'blocked' and self.reason == reason:
            return
        if self.mode == 'connected' and not self.cfg['AutoUnlockWhenVpnBack']:
            self.hold = True
        self.mode = 'blocked'
        self.set_reason(key, *args)
        log('BLOCKED: %s' % reason)

    def connect(self):
        self.mode, self.fail = 'connected', 0
        self.set_reason()
        self.vpn_if, self.vpn_index = self.dev, ifindex(self.dev)
        log('CONNECTED: ip=%s interface=%s' % (self.ip, self.vpn_if))

    def on_ip(self, ip):
        self.last_ip = time.monotonic()
        if self.mode in ('paused', 'setup') or self.manual:
            return
        self.take_ip(ip)
        if self.check['result'] == 'c1_ip':
            if not ip:
                self.end_check('c1_noresp')
            elif ip not in self.allowed():
                self.end_check('c1_badip', ip)
            elif self.mode != 'connected' or not self.cfg['SyncTimeZone']:
                self.end_check('c1_iponly')
            else:
                self.check['result'] = 'geo'     # finished in verify_zone()

    # --- "Check now": the IP comes first, then the real time zone is compared with it
    def end_check(self, result, ip=''):
        self.check = {'result': result, 'ip': ip, 'at': time.monotonic()}

    def start_check_now(self):
        if self.mode in ('paused', 'setup') or self.manual:
            self.end_check('c1_closed')
            return
        self.check = {'result': 'c1_ip', 'ip': '', 'at': time.monotonic()}
        self.last_ip = 0
        self.geo_retry = 0

    def verify_zone(self):
        c = self.check
        if c['result'] == 'c1_ip' and self.dev not in self.tuns:
            self.end_check('c1_noresp')
        if c['result'] != 'geo':
            return
        if self.mode != 'connected':
            self.end_check('c1_noresp')
            return
        g = self.geo.get(self.ip)
        if not g:
            if time.monotonic() - c['at'] > 25:
                self.end_check('c1_nogeo')
            return
        if current_tz() == g['tz']:
            self.end_check('c1_okl')
            return
        log('Check: the time zone did not match the IP, setting it again')
        if not self.state.get('OrigTimeZone'):
            self.state['OrigTimeZone'] = current_tz()
            self.save()
        set_tz(g['tz'])
        self.end_check('c1_fixedl' if current_tz() == g['tz'] else 'k_wrong')

    def take_ip(self, ip):
        if ip:
            self.ip = ip
        if ip and ip in self.allowed() and self.dev in self.tuns:
            self.fail = 0
            if self.hold:
                self.set_reason('r_back')
            elif self.mode != 'connected':
                self.connect()
        elif ip:
            self.block('r_ip', ip)
        else:
            self.fail += 1
            if self.mode != 'blocked' and self.fail >= self.cfg['FailuresBeforeKill']:
                self.block('r_noresp')

    def update_geo(self):
        c = self.cfg
        if self.mode == 'connected':
            if self.geo_ip == self.ip or not (c['SyncTimeZone'] or c['DisableLocationServiceOnVpn']):
                return
            g = self.geo.get(self.ip)
            if not g:
                if time.monotonic() >= self.geo_retry:
                    self.geo_retry = time.monotonic() + 30
                    self.background('geo', geo_lookup, self.ip)
                return
            if c['SyncTimeZone']:
                if not self.state.get('OrigTimeZone'):
                    self.state['OrigTimeZone'] = current_tz()
                    self.save()
                if set_tz(g['tz']):
                    log('Time zone set to %s (%s)' % (g['tz'], g['label']))
            if c['DisableLocationServiceOnVpn'] and not self.state.get('GeoClueMasked'):
                if run('systemctl', 'mask', '--runtime', '--now', 'geoclue.service')[0] == 0:
                    self.state['GeoClueMasked'] = True
                    self.save()
            self.geo_ip = self.ip
        elif self.state.get('OrigTimeZone') or self.state.get('GeoClueMasked'):
            if self.mode in ('paused', 'setup') or c['RestoreSettingsWhenDisconnected']:
                if time.monotonic() >= self.restore_retry:
                    self.geo_ip = None
                    self.restore_retry = 0 if restore_geo(self.state) else time.monotonic() + 10
        else:
            self.geo_ip = None

    def sync_rules(self):
        if self.mode in ('paused', 'setup'):
            want = None
        elif self.manual:
            want = 'full'
        elif self.mode == 'connected':
            want = 'open' if self.cfg['AlwaysOn'] else ('v6' if self.cfg['BlockIPv6Leak'] else None)
        elif self.mode == 'starting' and not self.cfg['AlwaysOn']:
            want = None
        else:
            want = 'locked'
        text = build_rules(self.cfg, want, self.vpn_if, self.tuns, self.servers) if want else ''
        if text != self.rules or (text and not table_exists()):
            load_rules(text)
            self.rules = text

    def tick(self):
        while True:
            try:
                name, epoch, args, res = self.results.get_nowait()
            except queue.Empty:
                break
            self.jobs.discard(name)
            if name in ('update-check', 'update-download'):
                self.on_update(name, res or {'state': 'failed', 'error': ''})
                continue
            if epoch != self.epoch:
                continue
            if name == 'ip':
                self.on_ip(res or '')
            elif name == 'geo' and res:
                self.geo[args[0]] = res
            elif name == 'dns' and res:
                ips, ok = res
                new = ips if ok else sorted(set(ips) | set(self.servers))
                if new != self.servers:
                    self.servers = new
                    self.state['ServerIPs'] = new
                    self.save()
        now = time.monotonic()
        if self.mode not in ('paused', 'setup'):
            self.tuns = [self.cfg['VpnInterface']] if self.cfg['VpnInterface'] else tunnels()
            self.dev = route_dev()
            if self.mode == 'connected' and (self.dev != self.vpn_if or ifindex(self.vpn_if) != self.vpn_index):
                self.epoch += 1
                self.last_ip = 0
                self.block('r_route', self.dev or 'none')
            in_tunnel = self.dev in self.tuns
            if not in_tunnel and self.mode == 'starting':
                self.block('r_novpn')
            if in_tunnel and not self.manual and (not self.last_ip or now - self.last_ip >= self.cfg['IpCheckSeconds']):
                self.sync_rules()        # the check needs its opening in the firewall first
                self.background('ip', public_ip)
            if not self.last_resolve or now - self.last_resolve >= 600:
                self.last_resolve = now
                self.background('dns', resolve, list(self.cfg['VpnServers']))
        self.sync_rules()
        self.verify_zone()
        self.update_geo()
        self.auto_update()

    # --- updates: only through the verified VPN, so GitHub never sees the real IP
    def auto_update(self):
        now = time.time()
        if self.upd['state'] == 'install':
            if time.monotonic() > self.upd_deadline:
                self.upd = {'state': 'failed', 'error': 'The package manager did not finish. See: journalctl -u vpn-killswitch-update'}
            return
        if self.cfg['CheckUpdates'] and self.mode == 'connected' and not self.jobs & {'update-check', 'update-download'}:
            if now - self.state.get('LastUpdateCheck', 0) >= 86400 and time.monotonic() - self.upd_try >= 3600:
                self.start_check()

    def start_check(self):
        if not UPDATE_SOURCE or self.upd['state'] in ('checking', 'download', 'install'):
            return
        if self.mode != 'connected':
            self.upd = {'state': 'needvpn'}
            return
        self.upd_try = time.monotonic()
        self.upd = {'state': 'checking'}
        self.background('update-check', check_update)

    def can_install(self):
        return bool(self.upd_info and self.upd_info['signed'] and self.upd_info['kind'])

    def start_install(self):
        if self.upd['state'] in ('checking', 'download', 'install') or not self.can_install():
            return
        if self.mode != 'connected':
            self.upd = {'state': 'needvpn'}
            return
        self.upd = {'state': 'download'}
        self.background('update-download', fetch_update, self.upd_info)

    def on_update(self, name, res):
        self.upd = {'state': res['state'], 'error': res.get('error', '')}
        if res.get('error'):
            log('Update: %s' % res['error'])
        if name == 'update-download':
            if res['state'] == 'ready':
                try:
                    install_package(self.upd_info, res['path'])
                    log('Installing update %s' % self.upd_info['version'])
                    self.upd = {'state': 'install'}
                    self.upd_deadline = time.monotonic() + 600
                except OSError as e:
                    self.upd = {'state': 'failed', 'error': str(e)}
            return
        if res['state'] in ('new', 'latest', 'none'):
            self.state['LastUpdateCheck'] = time.time()
            self.save()
        self.upd_info = res if res['state'] == 'new' else None
        if self.upd_info:
            log('Update available: %s' % res['version'])
            if self.cfg['AutoInstallUpdates']:
                self.start_install()

    def update_status(self):
        i = self.upd_info or {}
        return {'state': self.upd['state'], 'error': self.upd.get('error', ''), 'version': i.get('version', ''), 'notes': i.get('notes', ''),
                'last': self.state.get('LastUpdateCheck', 0), 'can_install': self.can_install()}

    # --- commands from the command line and the control panel
    def status(self):
        dev = route_dev()
        return {'version': VERSION, 'mode': self.mode, 'reason': self.reason, 'reason_key': self.reason_key, 'reason_args': self.reason_args,
                'manual': self.manual, 'hold': self.hold,
                'ip': self.ip, 'allowed': self.allowed(), 'vpn_interface': self.vpn_if, 'route': dev,
                'route_is_tunnel': dev in ([self.cfg['VpnInterface']] if self.cfg['VpnInterface'] else tunnels()),
                'location': (self.geo.get(self.ip) or {}).get('label', ''), 'timezone': current_tz(),
                'update': self.update_status(), 'expected_timezone': (self.geo.get(self.ip) or {}).get('tz', ''),
                'check': dict(self.check, age=time.monotonic() - self.check['at']),
                'original_timezone': self.state.get('OrigTimeZone', ''), 'config': self.cfg,
                'interfaces': sorted(n for n in os.listdir('/sys/class/net') if n != 'lo'),
                'autostart': run('systemctl', 'is-enabled', '--quiet', SERVICE)[0] == 0}

    def command(self, req):
        cmd = req.get('cmd')
        if cmd == 'status':
            return self.status()
        if cmd == 'block':
            if not self.configured():
                raise KsError('e_setupfirst', 'Set your VPN server first.')
            self.epoch += 1
            self.manual = self.hold = True
            self.block('r_manual')
        elif cmd == 'unlock':
            self.epoch += 1
            self.manual = self.hold = False
            self.mode = 'paused' if self.configured() else 'setup'
            self.set_reason()
            log('Unlocked and paused')
        elif cmd == 'resume':
            self.epoch += 1
            self.manual = self.hold = False
            self.mode, self.fail, self.last_ip = 'starting' if self.configured() else 'setup', 0, 0
            self.set_reason()
            log('Monitoring resumed')
        elif cmd == 'set':
            changes = req.get('config')
            if not isinstance(changes, dict) or [k for k in changes if k not in DEFAULTS]:
                raise ValueError('Unknown setting')
            new = check_config(dict(self.cfg, **changes))
            write_json(CONFIG_PATH, new)
            self.cfg = self.state['LastGoodConfig'] = new
            self.save()
            if set(changes) - {'CheckUpdates', 'AutoInstallUpdates'}:
                self.geo_ip = None
                self.apply_config()
            log('Settings changed: %s' % ', '.join(sorted(changes)))
        elif cmd == 'check':
            self.start_check_now()
        elif cmd == 'update-check':
            self.start_check()
            return self.status()
        elif cmd == 'update-install':
            self.start_install()
            return self.status()
        elif cmd == 'autostart':
            rc, _, err = run('systemctl', 'enable' if req.get('on') else 'disable', SERVICE, timeout=30)
            if rc:
                raise ValueError(err)
        elif cmd == 'current-ip':
            # Only an IP seen through the VPN: never whitelist the real IP by mistake
            if self.dev not in self.tuns and not (self.mode in ('setup', 'paused') and route_dev() in tunnels()):
                raise KsError('e_vpnfirst', 'The VPN is not connected. Connect it first, otherwise your real IP would be allowed.')
            ip = public_ip()
            if not ip:
                raise KsError('e_noip', 'Could not get your public IP right now.')
            return {'ip': ip}
        else:
            raise ValueError('Unknown command')
        self.tick()
        return self.status()

    def handle(self, conn):
        with conn:
            conn.settimeout(2)
            try:
                _, uid, _ = struct.unpack('3i', conn.getsockopt(socket.SOL_SOCKET, socket.SO_PEERCRED, 12))
                if not may_control(uid):
                    raise KsError('e_denied', 'Not allowed. Use an administrator account (group sudo or wheel).')
                data = b''
                while not data.endswith(b'\n') and len(data) < 65536:
                    part = conn.recv(4096)
                    if not part:
                        break
                    data += part
                req = json.loads(data.decode('utf-8'))
                if not isinstance(req, dict):
                    raise ValueError('Bad request')
                res = {'ok': True, 'data': self.command(req)}
            except Exception as e:
                res = {'ok': False, 'error': str(e), 'key': getattr(e, 'key', ''), 'args': getattr(e, 'params', [])}
            try:
                conn.sendall(json.dumps(res).encode('utf-8') + b'\n')
            except OSError:
                pass

    def serve(self):
        os.makedirs(RUN_DIR, exist_ok=True)
        if os.path.exists(KEEP_FLAG):
            os.unlink(KEEP_FLAG)
        if os.path.exists(SOCK_PATH):
            os.unlink(SOCK_PATH)
        srv = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        srv.bind(SOCK_PATH)
        os.chmod(SOCK_PATH, 0o666)       # the caller is checked in handle()
        srv.listen(8)
        srv.settimeout(0.5)
        for s in (signal.SIGTERM, signal.SIGINT):
            signal.signal(s, lambda *a: setattr(self, 'stopping', True))
        if self.state.get('LastVersion') not in (None, VERSION):
            log('Updated from %s to %s' % (self.state['LastVersion'], VERSION))
        self.state['LastVersion'] = VERSION
        self.save()
        for f in ('vpn-killswitch.deb', 'vpn-killswitch.rpm'):
            if os.path.exists(UPDATE_DIR + '/' + f):
                os.unlink(UPDATE_DIR + '/' + f)
        log('Started. Version %s, allowed: %s' % (VERSION, ', '.join(self.allowed()) or '(not set up)'))
        next_tick, ready, last_err = 0, False, ''
        while not self.stopping:
            if time.monotonic() >= next_tick or not self.results.empty():
                try:
                    self.tick()
                    last_err = ''
                except Exception as e:
                    if str(e) != last_err:
                        last_err = str(e)
                        log('ERROR: %s' % e)
                next_tick = time.monotonic() + self.cfg['RouteCheckSeconds']
                if not ready:
                    ready = True
                    sd_ready()
            try:
                conn, _ = srv.accept()
            except socket.timeout:
                continue
            except OSError:
                continue
            self.handle(conn)
        if os.path.exists(KEEP_FLAG) or run('systemctl', 'is-system-running')[1].strip() == 'stopping':
            log('Stopped, rules kept')
        else:
            cleanup()
            log('Stopped, internet open')


def sd_ready():
    addr = os.environ.get('NOTIFY_SOCKET')
    if addr:
        with socket.socket(socket.AF_UNIX, socket.SOCK_DGRAM) as s:
            s.sendto(b'READY=1', '\0' + addr[1:] if addr[0] == '@' else addr)


def may_control(uid):
    if uid == 0:
        return True
    try:
        u = pwd.getpwuid(uid)
    except KeyError:
        return False
    for g in ADMIN_GROUPS:
        try:
            e = grp.getgrnam(g)
        except KeyError:
            continue
        if u.pw_name in e.gr_mem or u.pw_gid == e.gr_gid:
            return True
    return False


def cleanup():
    load_rules('')
    restore_geo(read_json(STATE_PATH))


# ---------------------------------------------------------------- command line
def ask(cmd, **kw):
    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
    s.settimeout(40)
    try:
        s.connect(SOCK_PATH)
        s.sendall(json.dumps(dict(kw, cmd=cmd)).encode('utf-8') + b'\n')
        data = b''
        while not data.endswith(b'\n'):
            part = s.recv(65536)
            if not part:
                break
            data += part
    except (FileNotFoundError, ConnectionRefusedError):
        raise ConnectionError('The service is not running. Start it with: sudo systemctl start vpn-killswitch')
    finally:
        s.close()
    res = json.loads(data.decode('utf-8'))
    if not res['ok']:
        err = KsError(res.get('key', ''), '')
        err.args, err.params = (res['error'],), res.get('args', [])
        raise err
    return res['data']


STATE_TEXT = {'connected': 'Connected via VPN - internet open', 'blocked': 'Internet blocked',
              'starting': 'Checking...', 'paused': 'Paused - internet open, not protected',
              'setup': 'Not set up yet - internet open, not protected'}

USAGE = '''VPN Kill Switch %s

  vpn-killswitch status               show the current state
  vpn-killswitch setup current        allow the current VPN IP and start (connect the VPN first)
  vpn-killswitch setup IP [IP ...]    set the VPN server addresses (domain or IP) and start
  vpn-killswitch check                check the IP first, then the time zone, and correct it
  vpn-killswitch block                block the internet now, until "resume"
  vpn-killswitch unlock               open the internet and pause monitoring (also the emergency unlock)
  vpn-killswitch resume               resume monitoring
  vpn-killswitch get                  show all settings
  vpn-killswitch set NAME VALUE       change a setting, e.g. set AllowLan false
  vpn-killswitch autostart on|off     start with the system or not
  vpn-killswitch update               look for a new version and install it
  vpn-killswitch log                  show the log
''' % VERSION


def show(st):
    print('State:         %s' % STATE_TEXT[st['mode']])
    if st['reason']:
        print('Reason:        %s' % st['reason'])
    print('Public IP:     %s%s' % (st['ip'] or '-', '  (%s)' % st['location'] if st['location'] else ''))
    print('Allowed IPs:   %s' % (', '.join(st['allowed']) or '(none)'))
    print('Traffic route: %s%s' % (st['route'] or 'none', '  (tunnel)' if st['route_is_tunnel'] else ''))
    print('Time zone:     %s%s' % (st['timezone'], '  (normally %s)' % st['original_timezone'] if st['original_timezone'] else ''))


def main(a):
    cmd = a[0] if a else 'help'
    if cmd == 'daemon':
        Daemon().serve()
    elif cmd == 'cleanup':
        cleanup()
    elif cmd == 'status' and len(a) == 1:
        show(ask('status'))
    elif cmd == 'setup' and len(a) > 1:
        servers = [ask('current-ip')['ip']] if a[1:] == ['current'] else a[1:]
        ask('set', config={'VpnServers': servers})
        ask('resume')
        for _ in range(8):               # give the first check a few seconds
            time.sleep(1)
            st = ask('status')
            if st['mode'] == 'connected':
                break
        show(st)
        if st['mode'] != 'connected':
            print('\nNot connected yet. If your VPN is up, its server address may differ from its public IP:\n'
                  'run setup again with both, e.g.  vpn-killswitch setup vpn.example.com 203.0.113.5')
    elif cmd in ('block', 'resume', 'unlock') and len(a) == 1:
        try:
            show(ask(cmd))
        except ConnectionError:
            if cmd != 'unlock' or os.geteuid() != 0:
                raise
            cleanup()                    # the service is dead: remove the rules directly
            print('The service is not running. The rules were removed and the internet is open.')
    elif cmd == 'check' and len(a) == 1:
        st = ask('check')
        while st['check']['result'] in ('c1_ip', 'geo'):
            time.sleep(0.5)
            st = ask('status')
        res = st['check']['result']
        print({'c1_okl': 'Checked: IP and time zone match.', 'c1_fixedl': 'Fixed: the time zone matches your IP again.',
               'c1_badip': 'Your IP has changed to %s. The internet was blocked.' % st['check']['ip'], 'c1_iponly': 'Checked: your IP is allowed.',
               'c1_nogeo': 'IP is allowed, but its location could not be found.', 'c1_closed': 'Open the internet first, then check.',
               'c1_noresp': 'No answer from the internet. Check your VPN.'}.get(res, 'The time zone could not be set.'))
        return 0 if res in ('c1_okl', 'c1_fixedl', 'c1_iponly') else 1
    elif cmd == 'get' and len(a) == 1:
        print(json.dumps(ask('status')['config'], indent=2))
    elif cmd == 'set' and len(a) >= 3 and a[1] in DEFAULTS:
        old = DEFAULTS[a[1]]
        if isinstance(old, list):
            val = [x for x in a[2:] if x]
        elif isinstance(old, bool):
            val = {'true': True, 'on': True, 'yes': True, 'false': False, 'off': False, 'no': False}.get(a[2].lower(), a[2])
        else:
            val = ' '.join(a[2:])
        ask('set', config={a[1]: val})
        print('Saved.')
    elif cmd == 'autostart' and a[1:] in (['on'], ['off']):
        ask('autostart', on=a[1] == 'on')
        print('Saved.')
    elif cmd == 'update' and len(a) == 1:
        u = ask('update-check')['update']
        while u['state'] == 'checking':
            time.sleep(1)
            u = ask('status')['update']
        if u['state'] != 'new':
            print({'latest': 'You have the latest version (%s).' % VERSION, 'none': 'No version has been published yet.',
                   'needvpn': 'Connect the VPN first.', 'badsig': 'The update was rejected: its signature is not valid.'}
                  .get(u['state'], 'The check failed: %s' % u['error']))
            return 0 if u['state'] in ('latest', 'none') else 1
        print('New version: %s\n%s' % (u['version'], u['notes']))
        if not u['can_install']:
            print('Download it from %s/releases/latest' % PROJECT['github'])
            return 0
        u = ask('update-install')['update']
        while u['state'] == 'download':
            time.sleep(1)
            u = ask('status')['update']
        if u['state'] != 'install':
            print('The update was not installed: %s' % (u['error'] or 'the downloaded file does not match'))
            return 1
        print('The update is being installed. See: journalctl -u vpn-killswitch-update')
    elif cmd == 'log' and len(a) == 1:
        os.execvp('journalctl', ['journalctl', '-u', SERVICE, '-n', '100', '--no-pager'])
    elif cmd in ('--version', 'version'):
        print(VERSION)
    else:
        print(USAGE)
        return 0 if cmd in ('help', '-h', '--help') else 2
    return 0


if __name__ == '__main__':
    try:
        sys.exit(main(sys.argv[1:]))
    except (OSError, ValueError, RuntimeError) as err:
        print('Error: %s' % err, file=sys.stderr)
        sys.exit(1)
