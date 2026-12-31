#!/usr/bin/env python3
"""Tells Bing and the other IndexNow search engines that the website changed. GitHub runs it after make_site.py."""
import json, re, urllib.request
from site_guide import KEY
urls = re.findall('<loc>(.*?)</loc>', open('site/sitemap.xml').read())
host = urls[0].split('/')[2]
data = json.dumps({'host': host, 'key': KEY, 'keyLocation': urls[0] + KEY + '.txt', 'urlList': urls}).encode()
req = urllib.request.Request('https://api.indexnow.org/indexnow', data, {'Content-Type': 'application/json; charset=utf-8'})
with urllib.request.urlopen(req, timeout=30) as r:
    print('IndexNow:', r.status, len(urls), 'addresses')
