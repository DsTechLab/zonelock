#!/usr/bin/env python3
"""Writes out/update.json for the release and signs it with the key in the UPDATE_KEY variable."""
import datetime, hashlib, json, os, re, subprocess, sys, tempfile
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
version = json.load(open('project/project.json', encoding='utf-8'))['version']
tag = os.environ.get('RELEASE_TAG', '')
if tag and tag != 'v' + version:
    sys.exit('Tag %s does not match version %s in project/project.json' % (tag, version))
notes = ''
if os.path.exists('CHANGELOG.md'):
    m = re.search(r'^## %s\b[^\n]*\n(.*?)(?=^## |\Z)' % re.escape(version), open('CHANGELOG.md', encoding='utf-8').read(), re.S | re.M)
    notes = m.group(1).strip() if m else ''
files = {}
for kind, end in (('windows', '-Setup.exe'), ('deb', '.deb'), ('rpm', '.rpm')):
    name, = [f for f in os.listdir('out') if f.endswith(end)]
    data = open('out/' + name, 'rb').read()
    files[kind] = {'name': name, 'size': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
info = {'version': version, 'date': datetime.date.today().isoformat(), 'notes': notes[:2000], 'files': files}
with open('out/update.json', 'w', encoding='utf-8', newline='\n') as f:
    json.dump(info, f, ensure_ascii=False, indent=1)
public, private = open('project/update-key.txt').read().strip(), os.environ.get('UPDATE_KEY', '').strip()
if not public:
    print('No update key: the app will announce new versions but not install them. See tools/make-key.sh')
elif not private:
    if tag:
        sys.exit('The secret UPDATE_KEY is missing, so this release cannot be signed.')
    print('update.json is not signed (no UPDATE_KEY)')
else:
    fd, key = tempfile.mkstemp()
    try:
        os.write(fd, private.replace('\r\n', '\n').encode() + b'\n'); os.close(fd)
        mod = subprocess.check_output(['openssl', 'rsa', '-in', key, '-noout', '-modulus'], stderr=subprocess.DEVNULL).decode()
        if mod.strip().replace('Modulus=', '') != public:
            sys.exit('UPDATE_KEY does not belong to project/update-key.txt')
        subprocess.check_call(['openssl', 'dgst', '-sha256', '-sign', key, '-out', 'out/update.json.sig', 'out/update.json'])
        print('update.json is signed')
    finally:
        os.unlink(key)
