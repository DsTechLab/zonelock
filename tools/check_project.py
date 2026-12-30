#!/usr/bin/env python3
"""Checks project/project.json before a build. A typing mistake in a donate address would send money to nobody."""
import hashlib, json, os, re, sys
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
j = json.load(open('project/project.json', encoding='utf-8'))
errors = []
if not re.match(r'^\d+\.\d+\.\d+$', j['version']): errors.append('version must look like 1.2.3')
if not re.match(r'^https://github\.com/[\w.-]+/[\w.-]+$', j['github']): errors.append('github must look like https://github.com/NAME/REPOSITORY')

def base58_ok(a):
    abc = '123456789ABCDEFGHJKLMNPQRSTUVWXYZabcdefghijkmnopqrstuvwxyz'
    if any(c not in abc for c in a): return False
    n = 0
    for c in a: n = n * 58 + abc.index(c)
    raw = n.to_bytes(25, 'big') if n < 256 ** 25 else b''
    return bool(raw) and hashlib.sha256(hashlib.sha256(raw[:21]).digest()).digest()[:4] == raw[21:]

shown = 0
for d in j.get('donate', []):
    name, a = d['name'], d['address']
    if not a: continue
    shown += 1
    if a != a.strip() or re.search(r'\s', a): errors.append('%s: the address contains a space' % name)
    elif re.search(r'TRC20|TRX|TRON', name, re.I) and not (a.startswith('T') and base58_ok(a)): errors.append('%s: this is not a valid TRON address' % name)
    elif re.search(r'ERC20|BEP20|ETH|BSC|BNB', name, re.I) and not re.match(r'^0x[0-9a-fA-F]{40}$', a): errors.append('%s: this is not a valid 0x address' % name)
if shown > 3: errors.append('At most 3 donate addresses fit in the window')
if errors: sys.exit('project/project.json: ' + '; '.join(errors))
print('project.json ok: version %s, %d donate address(es), update key: %s' % (j['version'], shown, 'yes' if os.path.getsize('project/update-key.txt') else 'no'))
