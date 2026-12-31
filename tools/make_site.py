#!/usr/bin/env python3
"""Writes the website (GitHub Pages) in four languages to the folder site/. GitHub runs it after every change."""
import html, json, os, shutil
import site_guide
os.chdir(os.path.join(os.path.dirname(os.path.abspath(__file__)), '..'))
P = json.load(open('project/project.json', encoding='utf-8'))
REPO = P['github']
OWNER, NAME = REPO.split('/')[-2:]
SITE = 'https://%s.github.io/%s/' % (OWNER.lower(), NAME)
EXE = REPO + '/releases/latest/download/ZoneLock-Setup.exe'
CLIENTS = 'WireGuard · OpenVPN · sing-box · v2rayN · Hiddify'
T = {
'en': dict(dir='ltr', name='English', path='',
  title='ZoneLock: VPN kill switch and time zone sync for Windows and Linux',
  desc='Free, open-source VPN kill switch for Windows and Linux. Blocks the internet when your VPN drops and sets your system time zone to the VPN location. Works with WireGuard, OpenVPN, sing-box, v2rayN and Hiddify.',
  h1='Your VPN drops. The internet closes.',
  lead='A free, open-source kill switch for the VPN client you already use, on Windows and Linux. When the VPN is back, the internet opens again. Your system time zone follows the VPN location too.',
  win='Download for Windows', lin='Download for Linux', src='Source code on GitHub', works='Works with', tun='sing-box, v2rayN and Hiddify need TUN mode.',
  alt='The panel turns from protected to blocked when the VPN drops',
  how='What it does', feats=[
   ('Checks your real public IP', 'The internet stays open only while your public IP is one you allowed. A VPN app that says "connected" is not enough.'),
   ('Closes everything else', 'Firewall rules block traffic outside the VPN, IPv6 included. You can keep your local network reachable.'),
   ('Matches the time zone', 'It sets the time zone, and on Windows the region, to the VPN location. Your own settings come back afterwards.'),
   ('No account, no telemetry', 'The code is public under GPL-3.0, and updates are signed.')],
  start='Get started', steps=['Connect your VPN.', 'Install the app and open it.', 'Add your VPN server. The app now guards the connection.'],
  faq='Questions', qa=[
   ('What is a VPN kill switch?', 'It blocks the internet when the VPN connection drops. Without one, your computer usually continues over the normal connection, with your real IP address.'),
   ('My VPN app already has a kill switch. Do I need this?', 'Maybe not. This app helps when your client has none, when you use your own server, or when you also want the public IP checked.'),
   ('Why does the time zone matter?', 'Websites can read the time zone of your system. If it does not match your VPN location, that difference can show that you use a VPN. ZoneLock changes the time zone, so the clock and date you see change with it. It does not change what your browser reveals in other ways.'),
   ('How fast does it react?', 'On Windows it closes the internet after it notices the drop, so traffic can use your real IP for a few seconds. On Linux, traffic outside the tunnel is blocked all the time by default.'),
   ('Why does Windows show a warning?', 'The installer is not code-signed yet, so SmartScreen does not know it. Compare the file with SHA256SUMS.txt on the release page.'),
   ('The internet stays closed. What do I do?', 'Reconnect the VPN. To open the internet without it, use Emergency Unlock in the Windows Start menu, or run "sudo zonelock unlock" on Linux.')],
  foot='Problem or idea?', issue='Tell us on GitHub'),
'fa': dict(dir='rtl', name='فارسی', path='fa/',
  title='برنامهٔ ZoneLock: قطع اینترنت هنگام قطع VPN و هماهنگی منطقهٔ زمانی',
  desc='برنامهٔ رایگان و متن‌باز kill switch برای Windows و Linux. با قطع شدن VPN، اینترنت را می‌بندد و منطقهٔ زمانی سیستم را با محل VPN هماهنگ می‌کند. سازگار با WireGuard، OpenVPN و حالت TUN در sing-box، v2rayN و Hiddify.',
  h1='اتصال VPN قطع شد؟ اینترنت بسته می‌شود.',
  lead='یک kill switch رایگان و متن‌باز برای همان VPN که الان استفاده می‌کنید، روی Windows و Linux. با وصل شدن دوبارهٔ VPN، اینترنت هم باز می‌شود. منطقهٔ زمانی سیستم هم با محل VPN هماهنگ می‌شود.',
  win='دانلود برای Windows', lin='دانلود برای Linux', src='کد برنامه در GitHub', works='سازگار با', tun='برنامه‌های sing-box، v2rayN و Hiddify باید در حالت TUN باشند.',
  alt='پنل برنامه هنگام قطع VPN از حالت محافظت به حالت بسته می‌رود',
  how='چه کاری انجام می‌دهد', feats=[
   ('بررسی IP واقعی', 'اینترنت فقط تا وقتی باز است که IP عمومی شما یکی از IPهای مجاز باشد. نوشتهٔ «متصل» در برنامهٔ VPN کافی نیست.'),
   ('بستن بقیهٔ راه‌ها', 'قوانین firewall ترافیک بیرون از VPN را می‌بندند، از جمله IPv6. دسترسی به شبکهٔ محلی را می‌توانید باز نگه دارید.'),
   ('هماهنگی منطقهٔ زمانی', 'منطقهٔ زمانی و در Windows کشور را با محل VPN هماهنگ می‌کند و بعد تنظیمات خودتان را برمی‌گرداند.'),
   ('بدون حساب و بدون جمع‌آوری اطلاعات', 'کد برنامه با مجوز GPL-3.0 در دسترس همه است و به‌روزرسانی‌ها امضا دارند.')],
  start='شروع کار', steps=['به VPN وصل شوید.', 'برنامه را نصب و باز کنید.', 'سرور VPN خود را اضافه کنید. از این لحظه برنامه مراقب اتصال است.'],
  faq='پرسش‌ها', qa=[
   ('منظور از kill switch چیست؟', 'ابزاری است که با قطع شدن VPN، اینترنت را می‌بندد. بدون آن، سیستم معمولاً با اینترنت عادی و IP واقعی شما ادامه می‌دهد.'),
   ('برنامهٔ VPN من خودش kill switch دارد. باز هم لازم است؟', 'شاید نه. این برنامه وقتی به کار می‌آید که VPN شما چنین امکانی ندارد، سرور شخصی دارید یا می‌خواهید IP عمومی هم بررسی شود.'),
   ('منطقهٔ زمانی چه اهمیتی دارد؟', 'سایت‌ها می‌توانند منطقهٔ زمانی سیستم شما را بخوانند. اگر با محل VPN نخواند، همین تفاوت می‌تواند استفاده از VPN را نشان دهد. این برنامه منطقهٔ زمانی را عوض می‌کند و ساعت و تاریخی که می‌بینید با آن تغییر می‌کند. نشانه‌های دیگر مرورگر را تغییر نمی‌دهد.'),
   ('چقدر سریع واکنش نشان می‌دهد؟', 'در Windows بعد از تشخیص قطعی، اینترنت بسته می‌شود؛ پس ممکن است چند ثانیه ترافیک با IP واقعی برود. در Linux، ترافیک بیرون از تونل به‌طور پیش‌فرض همیشه بسته است.'),
   ('چرا Windows هشدار می‌دهد؟', 'فایل نصب هنوز امضای دیجیتال ندارد و SmartScreen آن را نمی‌شناسد. فایل را با SHA256SUMS.txt در صفحهٔ انتشار مقایسه کنید.'),
   ('اینترنت بسته مانده است. چه کنم؟', 'دوباره به VPN وصل شوید. برای باز کردن اینترنت بدون VPN، در منوی Start گزینهٔ Emergency Unlock را بزنید یا در Linux دستور "sudo zonelock unlock" را اجرا کنید.')],
  foot='مشکل یا پیشنهادی دارید؟', issue='در GitHub بنویسید'),
'zh-Hans': dict(dir='ltr', name='简体中文', path='zh/',
  title='ZoneLock：适用于 Windows 和 Linux 的 VPN 断网保护与时区同步',
  desc='免费开源的 VPN 断网保护工具，适用于 Windows 和 Linux。VPN 断开时自动阻断互联网，并让系统时区与 VPN 所在位置一致。支持 WireGuard、OpenVPN，以及 sing-box、v2rayN、Hiddify 的 TUN 模式。',
  h1='VPN 断开，网络随即关闭。',
  lead='免费开源的断网保护工具，配合您正在使用的 VPN 客户端，适用于 Windows 和 Linux。VPN 恢复后，网络会重新开放。',
  win='下载 Windows 版', lin='下载 Linux 版', src='GitHub 源代码', works='支持', tun='sing-box、v2rayN 和 Hiddify 需要开启 TUN 模式。',
  alt='VPN 断开时，面板从受保护变为已阻断',
  how='功能', feats=[
   ('检查真实的公网 IP', '只有公网 IP 在您允许的列表中时，网络才会开放。VPN 客户端显示“已连接”并不够。'),
   ('阻断其他流量', '防火墙规则会阻断 VPN 之外的流量，包括 IPv6。您可以选择保留局域网访问。'),
   ('同步时区', '让时区（Windows 上还包括区域）与 VPN 所在位置一致，之后恢复您的原设置。'),
   ('无需账号，不收集数据', '代码以 GPL-3.0 许可证公开，更新文件带有签名。')],
  start='开始使用', steps=['连接 VPN。', '安装并打开本程序。', '添加您的 VPN 服务器，程序即开始保护连接。'],
  faq='常见问题', qa=[
   ('什么是 VPN kill switch？', '它会在 VPN 断开时阻断互联网。没有它，电脑通常会改用普通网络，并以您的真实 IP 继续连接。'),
   ('我的 VPN 客户端已有此功能，还需要它吗？', '不一定。如果您的客户端没有此功能、您使用自建服务器，或希望同时检查公网 IP，本程序会有帮助。'),
   ('反应有多快？', '在 Windows 上，程序发现 VPN 断开后才会阻断网络，因此可能有几秒钟的流量使用真实 IP。在 Linux 上，隧道之外的流量默认始终被阻断。'),
   ('为什么 Windows 会显示警告？', '安装程序尚未进行代码签名，SmartScreen 无法识别。请用发布页面上的 SHA256SUMS.txt 核对文件。'),
   ('网络一直被阻断怎么办？', '请重新连接 VPN。如需在没有 VPN 时开放网络，请使用 Windows 开始菜单中的 Emergency Unlock，或在 Linux 上运行 "sudo zonelock unlock"。')],
  foot='遇到问题或有建议？', issue='在 GitHub 上告诉我们'),
'ru': dict(dir='ltr', name='Русский', path='ru/',
  title='ZoneLock: VPN kill switch и часовой пояс по VPN для Windows и Linux',
  desc='Бесплатный kill switch с открытым кодом для Windows и Linux. Блокирует интернет при обрыве VPN и ставит часовой пояс по расположению VPN. Работает с WireGuard, OpenVPN и режимом TUN в sing-box, v2rayN и Hiddify.',
  h1='VPN отключился — интернет закрыт.',
  lead='Бесплатный kill switch с открытым кодом для VPN-клиента, которым вы уже пользуетесь, в Windows и Linux. Когда VPN снова работает, интернет открывается.',
  win='Скачать для Windows', lin='Скачать для Linux', src='Исходный код на GitHub', works='Работает с', tun='Для sing-box, v2rayN и Hiddify нужен режим TUN.',
  alt='При обрыве VPN панель переходит из состояния «защищено» в «заблокировано»',
  how='Что делает программа', feats=[
   ('Проверяет настоящий внешний IP', 'Интернет открыт, только пока ваш внешний IP есть в списке разрешённых. Надписи «подключено» в VPN-клиенте недостаточно.'),
   ('Закрывает остальные пути', 'Правила брандмауэра блокируют трафик вне VPN, включая IPv6. Доступ к локальной сети можно оставить.'),
   ('Меняет часовой пояс', 'Часовой пояс, а в Windows и регион, соответствуют расположению VPN. Потом возвращаются ваши настройки.'),
   ('Без учётной записи и телеметрии', 'Код открыт по лицензии GPL-3.0, обновления подписаны.')],
  start='Как начать', steps=['Подключите VPN.', 'Установите и откройте программу.', 'Добавьте свой VPN-сервер. Теперь программа следит за соединением.'],
  faq='Вопросы', qa=[
   ('Что такое VPN kill switch?', 'Это функция, которая блокирует интернет при обрыве VPN. Без неё компьютер обычно продолжает работать через обычное подключение с вашим настоящим IP.'),
   ('В моём VPN-клиенте уже есть kill switch. Нужна ли эта программа?', 'Возможно, нет. Она полезна, если в клиенте такой функции нет, если у вас свой сервер или если нужно проверять и внешний IP.'),
   ('Как быстро она срабатывает?', 'В Windows интернет закрывается после того, как программа заметит обрыв, поэтому несколько секунд трафик может идти с настоящего IP. В Linux трафик вне туннеля по умолчанию заблокирован всегда.'),
   ('Почему Windows показывает предупреждение?', 'Установщик пока не подписан, и SmartScreen его не знает. Сверьте файл с SHA256SUMS.txt на странице релиза.'),
   ('Интернет остаётся закрытым. Что делать?', 'Подключите VPN снова. Чтобы открыть интернет без VPN, выберите Emergency Unlock в меню «Пуск» или выполните "sudo zonelock unlock" в Linux.')],
  foot='Проблема или идея?', issue='Напишите на GitHub'),
}
CSS = '''*{box-sizing:border-box}body{margin:0;background:#f4f7f8;color:#18222b;font:17px/1.65 system-ui,-apple-system,"Segoe UI",Tahoma,"Noto Sans",sans-serif}
a{color:#0b5f4c}a:focus-visible{outline:3px solid #1d4f86;outline-offset:3px}main,header,footer{max-width:940px;margin:0 auto;padding:0 20px}
header{display:flex;flex-wrap:wrap;gap:6px 18px;align-items:center;justify-content:space-between;padding-block:18px}header nav{display:flex;flex-wrap:wrap;gap:4px 16px}
h1{font-size:clamp(2rem,6vw,3.3rem);line-height:1.2;margin:36px 0 14px;text-wrap:balance}h2{font-size:1.6rem;line-height:1.3;margin:60px 0 14px}h3{font-size:1.1rem;margin:0 0 4px}
.lead{font-size:1.2rem;max-width:42em;margin:0 0 24px}.get{display:flex;flex-wrap:wrap;gap:12px 14px;align-items:center;margin-bottom:14px}
.b{background:#0b6b55;color:#fff;border:2px solid #0b6b55;border-radius:10px;padding:11px 20px;font-weight:700;text-decoration:none}.b:hover{background:#095a48}.b.o{background:none;color:#0b5f4c}.b.o:hover{background:#e2eeeb}
.note{color:#46545f;margin:4px 0}.demo{display:block;width:100%;max-width:727px;height:auto;margin:30px auto 0;border:1px solid #c5d0d7;border-radius:12px}
.f{display:grid;grid-template-columns:repeat(auto-fit,minmax(280px,1fr));gap:22px 40px}.f p{margin:0}ol{padding-inline-start:1.3em}li{margin:6px 0}
details{border-top:1px solid #c5d0d7;padding:12px 0}details:last-of-type{border-bottom:1px solid #c5d0d7}summary{cursor:pointer;font-weight:700}details p{margin:8px 0 2px;max-width:46em}
footer{padding-block:50px 40px;color:#46545f}
@media(prefers-color-scheme:dark){body{background:#10181d;color:#e6edf0}a,.b.o{color:#7fd0ba}.b{color:#fff}.b.o:hover{background:#1a2a2c}.note,footer{color:#a9b7bf}.demo,details,details:last-of-type{border-color:#34434c}}'''
ICON = "data:image/svg+xml,%3Csvg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 24 24'%3E%3Crect width='24' height='24' rx='5' fill='%230b6b55'/%3E%3Cpath d='M12 4l6 2.3v4.6c0 3.8-2.6 6.500-6 7.600-3.400-1.100-6-3.800-6-7.600V6.300z' fill='none' stroke='%23fff' stroke-width='1.600'/%3E%3C/svg%3E"
e = html.escape
shutil.rmtree('site', ignore_errors=True)
os.makedirs('site')
for f in ('demo.gif', 'social-preview.png'):
    shutil.copy('docs/' + f, 'site/' + f)
for code, t in T.items():
    root = '../' if t['path'] else ''
    alts = ''.join('<link rel="alternate" hreflang="%s" href="%s">\n' % (c, SITE + x['path']) for c, x in T.items()) + '<link rel="alternate" hreflang="x-default" href="%s">' % SITE
    langs = ''.join('<b>%s</b>' % x['name'] if c == code else '<a href="%s" lang="%s" hreflang="%s">%s</a>' % (root + x['path'] or './', c, c, x['name']) for c, x in T.items())
    ld = [{'@context': 'https://schema.org', '@type': 'SoftwareApplication', 'name': 'ZoneLock', 'operatingSystem': 'Windows 10, Windows 11, Linux',
           'applicationCategory': 'SecurityApplication', 'softwareVersion': P['version'], 'description': t['desc'], 'url': SITE + t['path'], 'downloadUrl': REPO + '/releases/latest',
           'license': 'https://www.gnu.org/licenses/gpl-3.0.html', 'image': SITE + 'social-preview.png', 'inLanguage': code, 'offers': {'@type': 'Offer', 'price': '0', 'priceCurrency': 'USD'}}]
    page = f'''<!DOCTYPE html>
<html lang="{code}" dir="{t['dir']}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<title>{e(t['title'])}</title>
<meta name="description" content="{e(t['desc'])}">
<link rel="canonical" href="{SITE + t['path']}">
{alts}
<meta property="og:type" content="website">
<meta property="og:title" content="{e(t['title'])}">
<meta property="og:description" content="{e(t['desc'])}">
<meta property="og:url" content="{SITE + t['path']}">
<meta property="og:image" content="{SITE}social-preview.png">
<meta name="twitter:card" content="summary_large_image">
<link rel="icon" href="{ICON}">
<style>{CSS}</style>
<script type="application/ld+json">{json.dumps(ld[0], ensure_ascii=False)}</script>
</head>
<body>
<header><b dir="ltr">ZoneLock</b><nav aria-label="Language">{langs}</nav></header>
<main>
<h1>{e(t['h1'])}</h1>
<p class="lead">{e(t['lead'])}</p>
<div class="get"><a class="b" href="{EXE}">{e(t['win'])}</a><a class="b o" href="{REPO}/releases/latest">{e(t['lin'])}</a><a href="{REPO}">{e(t['src'])}</a></div>
<p class="note">{e(t['works'])} <bdi dir="ltr">{CLIENTS}</bdi></p>
<p class="note">{e(t['tun'])}</p>
<img class="demo" src="{root}demo.gif" width="727" height="338" alt="{e(t['alt'])}">
<h2>{e(t['how'])}</h2>
<div class="f">{''.join('<div><h3>%s</h3><p>%s</p></div>' % (e(a), e(b)) for a, b in t['feats'])}</div>
<h2>{e(t['start'])}</h2>
<ol>{''.join('<li>%s</li>' % e(x) for x in t['steps'])}</ol>
<h2>{e(t['faq'])}</h2>
{''.join('<details><summary>%s</summary><p>%s</p></details>' % (e(a), e(b)) for a, b in t['qa'])}
</main>
<footer>{e(t['foot'])} <a href="{REPO}/issues/new/choose">{e(t['issue'])}</a> · <a href="{root}guide/" hreflang="en">Guide</a> · GPL-3.0</footer>
</body>
</html>
'''
    os.makedirs('site/' + t['path'], exist_ok=True)
    open('site/%sindex.html' % t['path'], 'w', encoding='utf-8', newline='\n').write(page)
open('site/sitemap.xml', 'w', newline='\n').write('<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + ''.join('<url><loc>%s</loc></url>\n' % x for x in [SITE + t['path'] for t in T.values()] + [SITE + 'guide/']) + '</urlset>\n')
open('site/google66340150e9eea426.html', 'w').write('google-site-verification: google66340150e9eea426.html')  # proves ownership to Google Search Console; keep it
site_guide.write(SITE, REPO, P['version'], CSS, ICON)
print('Website:', SITE)
