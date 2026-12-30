#!/usr/bin/env python3
"""Source of all translations. Run it after a change: it checks the texts and writes lang.json."""
import json, os, re, sys
L = ['en', 'fa', 'zh', 'ru']
S = {}
def t(key, *texts):
    assert key not in S and len(texts) == 4, key
    S[key] = dict(zip(L, texts))

# ---- states
t('st_connected', 'Connected via VPN - internet open', 'اتصال از طریق VPN برقرار و اینترنت باز است', '已通过 VPN 连接，可正常上网', 'Подключено через VPN, интернет открыт')
t('st_blocked', 'Internet blocked', 'اینترنت مسدود است', '互联网已阻断', 'Интернет заблокирован')
t('st_blocked_vpn', 'Internet blocked - reconnect the VPN', 'اینترنت مسدود است؛ VPN را دوباره وصل کنید', '互联网已阻断，请重新连接 VPN', 'Интернет заблокирован, переподключите VPN')
t('st_blocked_manual', 'Internet blocked by you', 'اینترنت به دستور شما مسدود است', '互联网已由您手动阻断', 'Интернет заблокирован вами')
t('st_starting', 'Checking...', 'در حال بررسی...', '正在检查...', 'Проверка...')
t('st_paused', 'Paused - internet open, not protected', 'نظارت متوقف است؛ اینترنت باز و بدون محافظت است', '已暂停：可正常上网，但未受保护', 'Пауза: интернет открыт, защиты нет')
t('st_setup', 'Not set up yet - internet open, not protected', 'هنوز تنظیم نشده؛ اینترنت باز و بدون محافظت است', '尚未设置：可正常上网，但未受保护', 'Не настроено: интернет открыт, защиты нет')
t('st_none', 'Service not available', 'سرویس در دسترس نیست', '服务不可用', 'Служба недоступна')

# ---- reasons
t('r_ip', 'Public IP {0} is not on the allowed list', 'IP عمومی {0} در فهرست مجاز نیست', '公网 IP {0} 不在允许列表中', 'Внешнего IP {0} нет в списке разрешённых')
t('r_noresp', 'No response from the internet (VPN down?)', 'پاسخی از اینترنت دریافت نشد؛ شاید VPN قطع شده باشد', '互联网无响应（VPN 是否已断开？）', 'Нет ответа из интернета (VPN отключён?)')
t('r_route', "VPN disconnected (traffic now goes through '{0}')", 'اتصال VPN قطع شد؛ مسیر فعلی ترافیک: {0}', 'VPN 已断开（流量现在经由“{0}”）', 'VPN отключён (трафик теперь идёт через «{0}»)')
t('r_novpn', 'VPN is not connected', 'VPN وصل نیست', 'VPN 未连接', 'VPN не подключён')
t('r_manual', 'Blocked manually', 'به‌صورت دستی مسدود شده است', '已手动阻断', 'Заблокировано вручную')
t('r_back', 'VPN is back - choose "Resume monitoring" to open the internet', 'VPN دوباره وصل شد؛ برای باز شدن اینترنت، «ادامهٔ نظارت» را بزنید', 'VPN 已恢复，请选择“恢复监控”以恢复上网', 'VPN снова работает: нажмите «Возобновить контроль», чтобы открыть интернет')
t('none', 'none', 'هیچ‌کدام', '无', 'нет')

# ---- menu and buttons
t('m_open', 'Open control panel', 'باز کردن پنل مدیریت', '打开控制面板', 'Открыть панель управления')
t('m_block', 'Block internet now', 'مسدود کردن اینترنت', '立即阻断互联网', 'Заблокировать интернет')
t('m_unlock', 'Open internet and pause', 'باز کردن و توقف نظارت', '恢复上网并暂停监控', 'Открыть интернет, пауза')
t('m_resume', 'Resume monitoring', 'ادامهٔ نظارت', '恢复监控', 'Возобновить контроль')
t('m_log', 'View log', 'مشاهدهٔ گزارش', '查看日志', 'Журнал')
t('m_exit', 'Exit (open internet and restore settings)', 'خروج، باز کردن اینترنت و بازگردانی تنظیمات', '退出（恢复上网并还原设置）', 'Выход (открыть интернет, вернуть настройки)')
t('b_check', 'Check now', 'بررسی فوری', '立即检查', 'Проверить сейчас')
t('b_save', 'Save and apply', 'ذخیره و اعمال', '保存并应用', 'Сохранить и применить')
t('b_undo', 'Undo changes', 'لغو تغییرات', '撤销更改', 'Отменить изменения')
t('b_hide', 'Hide', 'پنهان کردن', '隐藏', 'Скрыть')
t('b_exit', 'Exit app', 'خروج از برنامه', '退出程序', 'Выйти')
t('b_addip', 'Add my current VPN IP', 'افزودن IP فعلی VPN', '添加当前 VPN 的 IP', 'Добавить текущий IP VPN')

# ---- control panel
t('panel', 'Control panel', 'پنل مدیریت', '控制面板', 'Панель управления')
t('g_status', 'Status', 'وضعیت', '状态', 'Состояние')
t('g_conn', 'Connection', 'اتصال', '连接', 'Подключение')
t('g_settings', 'Settings', 'تنظیمات', '设置', 'Настройки')
t('language', 'Language', 'زبان', '语言', 'Язык')
t('f_state', 'State', 'وضعیت', '状态', 'Состояние')
t('f_ip', 'Public IP', 'IP عمومی', '公网 IP', 'Внешний IP')
t('f_allowed', 'Allowed IPs', 'IPهای مجاز', '允许的 IP', 'Разрешённые IP')
t('f_adapter', 'VPN adapter', 'کارت شبکهٔ VPN', 'VPN 网络适配器', 'Адаптер VPN')
t('f_route', 'Traffic route', 'مسیر ترافیک', '流量路径', 'Маршрут трафика')
t('f_location', 'Server location', 'موقعیت سرور', '服务器位置', 'Расположение сервера')
t('f_tz', 'Time zone', 'منطقهٔ زمانی', '时区', 'Часовой пояс')
t('f_region', 'Region', 'کشور یا منطقه', '国家或地区', 'Страна или регион')
t('f_locsvc', 'Location service', 'سرویس موقعیت مکانی', '定位服务', 'Служба геолокации')
t('f_last', 'Last check', 'آخرین بررسی', '上次检查', 'Последняя проверка')
t('l_servers', 'VPN servers (domain or IP, one per line)', 'سرورهای VPN؛ دامنه یا IP، هر کدام در یک خط', 'VPN 服务器（域名或 IP，每行一个）', 'Серверы VPN (домен или IP, по одному в строке)')
t('l_ips', 'Other allowed public IPs (one per line)', 'دیگر IPهای عمومی مجاز، هر کدام در یک خط', '其他允许的公网 IP（每行一个）', 'Другие разрешённые внешние IP (по одному)')
t('l_ports', 'VPN server ports (empty = all)', 'پورت‌های سرور VPN؛ خالی یعنی همه', 'VPN 服务器端口（留空表示全部）', 'Порты сервера VPN (пусто = все)')
t('l_ports_hint', 'e.g. 443, 51820 or 1000-2000', 'مثال: \u2066443, 51820\u2069 یا \u20661000-2000\u2069', '例如 443, 51820 或 1000-2000', 'например, 443, 51820 или 1000-2000')
t('l_iface', 'VPN network adapter', 'کارت شبکهٔ VPN', 'VPN 网络适配器', 'Сетевой адаптер VPN')
t('auto_detect', '(detect automatically)', 'تشخیص خودکار', '（自动检测）', '(определять автоматически)')

t('c_AlwaysOn', 'Always block traffic outside the VPN', 'مسدود کردن همیشگی ترافیک خارج از VPN', '始终阻断 VPN 之外的流量', 'Всегда блокировать трафик вне VPN')
t('c_AlwaysOn_tip', 'Recommended. When off, traffic is blocked only after the VPN drops: split routing works, but a short leak is possible.',
  'پیشنهاد می‌شود روشن بماند. در حالت خاموش، ترافیک فقط پس از قطع VPN مسدود می‌شود؛ مسیریابی تفکیکی (split routing) کار می‌کند، اما نشت کوتاه‌مدت ممکن است.',
  '建议开启。关闭后，仅在 VPN 断开后才阻断流量：可以使用分流，但可能出现短暂泄漏。',
  'Рекомендуется включить. Если выключено, трафик блокируется только после обрыва VPN: раздельная маршрутизация работает, но возможна кратковременная утечка.')
t('c_AutoUnlockWhenVpnBack', 'Open the internet when the VPN is back', 'باز شدن خودکار اینترنت پس از وصل شدن VPN', 'VPN 恢复后自动恢复上网', 'Открывать интернет, когда VPN вернётся')
t('c_AllowLan', 'Allow the local network (LAN)', 'مجاز بودن شبکهٔ محلی (LAN)', '允许访问局域网 (LAN)', 'Разрешить локальную сеть (LAN)')
t('c_BlockIPv6Leak', 'Block IPv6 outside the VPN', 'مسدود کردن IPv6 خارج از VPN', '阻断 VPN 之外的 IPv6', 'Блокировать IPv6 вне VPN')
t('c_SyncTimeZone', 'Set the time zone from the VPN location', 'تنظیم منطقهٔ زمانی بر اساس موقعیت VPN', '按 VPN 位置设置时区', 'Часовой пояс по расположению VPN')
t('c_SyncHomeLocation', 'Set the Windows region from the VPN location', 'تنظیم منطقهٔ Windows بر اساس موقعیت VPN', '按 VPN 位置设置 Windows 区域', 'Регион Windows по расположению VPN')
t('c_DisableLocationServiceOnVpn', 'Turn off the location service while on VPN', 'خاموش بودن موقعیت مکانی هنگام اتصال VPN', '使用 VPN 时关闭定位服务', 'Отключать геолокацию при работе VPN')
t('c_RestoreSettingsWhenDisconnected', 'Restore these settings when the VPN drops', 'بازگردانی این تنظیمات پس از قطع VPN', 'VPN 断开时还原这些设置', 'Возвращать эти настройки при обрыве VPN')
t('c_Autostart', 'Start with the system', 'اجرای خودکار با روشن شدن سیستم', '随系统启动', 'Запускать вместе с системой')

# ---- values
t('v_allowed', '{0}   (allowed)', '{0}   (مجاز)', '{0}   （允许）', '{0}   (разрешён)')
t('v_notallowed', '{0}   (NOT allowed)', '{0}   (غیرمجاز)', '{0}   （不允许）', '{0}   (НЕ разрешён)')
t('v_ports', 'server ports: {0}', 'پورت‌های سرور: {0}', '服务器端口：{0}', 'порты сервера: {0}')
t('v_manual', '{0}   (set by you)', '{0}   (انتخاب شما)', '{0}   （手动指定）', '{0}   (указан вами)')
t('v_auto', '{0}   (detected)', '{0}   (تشخیص خودکار)', '{0}   （自动检测）', '{0}   (определён автоматически)')
t('v_undetected', '(not detected yet)', 'هنوز تشخیص داده نشده', '（尚未检测到）', '(ещё не определён)')
t('v_noroute', '(no route - offline)', 'بدون مسیر؛ آفلاین', '（无路由，离线）', '(нет маршрута, нет сети)')
t('v_viavpn', '{0}   (through the VPN)', '{0}   (از طریق VPN)', '{0}   （经由 VPN）', '{0}   (через VPN)')
t('v_notvpn', '{0}   (NOT through the VPN)', '{0}   (خارج از VPN)', '{0}   （未经由 VPN）', '{0}   (НЕ через VPN)')
t('v_setby', '{0}   - set by VPN Kill Switch', '{0}   - تنظیم‌شده توسط VPN Kill Switch', '{0}   - 由 VPN Kill Switch 设置', '{0}   - задано VPN Kill Switch')
t('v_normally', '{0}   (normally {1})', '{0}   (حالت عادی: {1})', '{0}   （平时为 {1}）', '{0}   (обычно {1})')
t('v_yours', '{0}   - your own setting', '{0}   - تنظیم خودتان', '{0}   - 您自己的设置', '{0}   - ваша настройка')
t('v_on', 'On', 'روشن', '开启', 'Включена')
t('v_off', 'Off', 'خاموش', '关闭', 'Отключена')
t('v_unknown', 'Unknown', 'نامشخص', '未知', 'Неизвестно')
t('v_interval', '{0}   (route every {1} s, IP every {2} s)', '{0}   (مسیر هر {1} ثانیه، IP هر {2} ثانیه)', '{0}   （路由每 {1} 秒，IP 每 {2} 秒）', '{0}   (маршрут каждые {1} с, IP каждые {2} с)')

# ---- notifications
t('n_blocked', 'Internet blocked!', 'اینترنت مسدود شد!', '互联网已阻断！', 'Интернет заблокирован!')
t('n_reconnect', 'Reconnect the VPN.', 'VPN را دوباره وصل کنید.', '请重新连接 VPN。', 'Переподключите VPN.')
t('n_resume', 'Use "Resume monitoring" to open it again.', 'برای باز شدن دوباره، «ادامهٔ نظارت» را بزنید.', '选择“恢复监控”即可重新上网。', 'Чтобы снова открыть, нажмите «Возобновить контроль».')
t('n_killfail', 'Could not block the internet!', 'مسدود کردن اینترنت ناموفق بود!', '无法阻断互联网！', 'Не удалось заблокировать интернет!')
t('n_fwerr', 'Firewall error: {0}', 'خطای فایروال: {0}', '防火墙错误：{0}', 'Ошибка брандмауэра: {0}')
t('n_restored', 'Connection restored', 'اتصال دوباره برقرار شد', '连接已恢复', 'Подключение восстановлено')
t('n_restored_x', 'The VPN is back. IP: {0}', 'VPN دوباره وصل شد. IP: {0}', 'VPN 已恢复。IP：{0}', 'VPN снова работает. IP: {0}')
t('n_active', 'Kill Switch active', 'Kill Switch فعال است', 'Kill Switch 已启用', 'Kill Switch включён')
t('n_active_x', 'IP: {0}   Adapter: {1}', 'IP: {0}   کارت شبکه: {1}', 'IP：{0}   适配器：{1}', 'IP: {0}   Адаптер: {1}')
t('n_open', 'Internet open', 'اینترنت باز شد', '已恢复上网', 'Интернет открыт')
t('n_open_x', 'Connected through the VPN. IP: {0}', 'اتصال از طریق VPN برقرار است. IP: {0}', '已通过 VPN 连接。IP：{0}', 'Подключено через VPN. IP: {0}')
t('n_paused', 'Monitoring paused', 'نظارت متوقف شد', '监控已暂停', 'Контроль приостановлен')
t('n_paused_x', 'The internet is open and not protected until you choose "Resume monitoring".', 'تا وقتی «ادامهٔ نظارت» را نزنید، اینترنت باز و بدون محافظت است.', '在您选择“恢复监控”之前，可以上网，但不受保护。', 'Интернет открыт и не защищён, пока вы не нажмёте «Возобновить контроль».')
t('n_geo', 'Region settings applied', 'تنظیمات منطقه اعمال شد', '区域设置已应用', 'Региональные настройки применены')
t('n_saved', 'Settings saved', 'تنظیمات ذخیره شد', '设置已保存', 'Настройки сохранены')
t('n_saved_x', 'Allowed IPs: {0}', 'IPهای مجاز: {0}', '允许的 IP：{0}', 'Разрешённые IP: {0}')
t('n_error', 'Error', 'خطا', '错误', 'Ошибка')

# ---- questions, first setup, errors
t('q_exit', 'Exiting turns off the Kill Switch and opens the internet without protection. Exit?', 'با خروج، Kill Switch خاموش می‌شود و اینترنت بدون محافظت باز می‌ماند. خارج می‌شوید؟', '退出后 Kill Switch 将关闭，您将在没有保护的情况下上网。确定退出吗？', 'После выхода Kill Switch отключится, а интернет откроется без защиты. Выйти?')
t('q_realip', 'Your traffic does not go through a VPN right now, so {0} looks like your real IP.\nIf you allow it, the Kill Switch will not block the internet when the VPN drops.\n\nAllow it anyway?',
  'ترافیک شما الان از VPN عبور نمی‌کند، پس {0} احتمالاً IP واقعی شماست.\nاگر آن را مجاز کنید، با قطع شدن VPN اینترنت مسدود نمی‌شود.\n\nبا این حال مجاز شود؟',
  '您的流量目前未经由 VPN，因此 {0} 很可能是您的真实 IP。\n如果允许它，VPN 断开时 Kill Switch 将不会阻断互联网。\n\n仍要允许吗？',
  'Сейчас ваш трафик не идёт через VPN, поэтому {0}, скорее всего, ваш настоящий IP.\nЕсли разрешить его, Kill Switch не заблокирует интернет при обрыве VPN.\n\nВсё равно разрешить?')
t('i_unlocked', 'All Kill Switch rules were removed. The internet is open. Time zone and region were restored.', 'همهٔ قوانین Kill Switch حذف شد. اینترنت باز است و منطقهٔ زمانی و منطقهٔ سیستم به حالت قبل برگشت.', '已移除所有 Kill Switch 规则。现在可以正常上网，时区和区域已还原。', 'Все правила Kill Switch удалены. Интернет открыт, часовой пояс и регион восстановлены.')
t('s_title', 'First setup', 'راه‌اندازی اولیه', '首次设置', 'Первая настройка')
t('s_text', 'Enter the VPN server domain or IP. Separate several with commas.\n\nThe internet stays open only while your public IP is one of these.', 'دامنه یا IP سرور VPN را وارد کنید. اگر چند مورد است، با ویرگول انگلیسی جدا کنید.\n\nاینترنت فقط وقتی باز می‌ماند که IP عمومی شما یکی از این‌ها باشد.', '请输入 VPN 服务器的域名或 IP，多个请用英文逗号分隔。\n\n只有当您的公网 IP 是其中之一时，才能上网。', 'Введите домен или IP сервера VPN. Несколько значений разделяйте запятыми.\n\nИнтернет остаётся открытым, только пока ваш внешний IP есть в этом списке.')
t('s_ip', 'Your current IP: {0}', 'IP فعلی شما: {0}', '您当前的 IP：{0}', 'Ваш текущий IP: {0}')
t('s_novpn', 'Your VPN is not connected. Enter the VPN server address yourself, or cancel, connect the VPN and start the app again.', 'VPN شما وصل نیست. نشانی سرور VPN را خودتان وارد کنید؛ یا انصراف دهید، VPN را وصل کنید و برنامه را دوباره اجرا کنید.', '您的 VPN 未连接。请手动输入 VPN 服务器地址；或取消，连接 VPN 后重新启动本程序。', 'VPN не подключён. Введите адрес сервера VPN вручную либо нажмите «Отмена», подключите VPN и запустите программу снова.')
t('s_linux', 'Connect your VPN, choose "Add my current VPN IP", then "Save and apply".', 'VPN را وصل کنید، «افزودن IP فعلی VPN» و سپس «ذخیره و اعمال» را بزنید.', '请先连接 VPN，点击“添加当前 VPN 的 IP”，然后点击“保存并应用”。', 'Подключите VPN, нажмите «Добавить текущий IP VPN», затем «Сохранить и применить».')
t('connecting', 'Connecting to the service...', 'در حال اتصال به سرویس...', '正在连接服务...', 'Подключение к службе...')
t('ok', 'OK', 'تأیید', '确定', 'ОК')
t('yes', 'Yes', 'بله', '是', 'Да')
t('no', 'No', 'خیر', '否', 'Нет')
t('cancel', 'Cancel', 'انصراف', '取消', 'Отмена')
t('e_server', "Invalid server: '{0}'", 'سرور نامعتبر است: {0}', '服务器无效：“{0}”', 'Неверный сервер: «{0}»')
t('e_ipv4', "Invalid IPv4 address: '{0}'", 'نشانی IPv4 نامعتبر است: {0}', 'IPv4 地址无效：“{0}”', 'Неверный адрес IPv4: «{0}»')
t('e_port', "Invalid port: '{0}'", 'پورت نامعتبر است: {0}', '端口无效：“{0}”', 'Неверный порт: «{0}»')
t('e_iface', "Invalid interface name: '{0}'", 'نام کارت شبکه نامعتبر است: {0}', '网络接口名称无效：“{0}”', 'Неверное имя интерфейса: «{0}»')
t('e_empty', 'Enter at least one VPN server or allowed IP.', 'دست‌کم یک سرور VPN یا IP مجاز وارد کنید.', '请至少输入一个 VPN 服务器或允许的 IP。', 'Укажите хотя бы один сервер VPN или разрешённый IP.')
t('e_noip', 'Could not get your public IP right now.', 'فعلاً دریافت IP عمومی شما ممکن نشد.', '暂时无法获取您的公网 IP。', 'Сейчас не удалось определить ваш внешний IP.')
t('e_vpnfirst', 'The VPN is not connected. Connect it first, otherwise your real IP would be allowed.', 'VPN وصل نیست. اول آن را وصل کنید، وگرنه IP واقعی شما مجاز می‌شود.', 'VPN 未连接。请先连接，否则会把您的真实 IP 加入允许列表。', 'VPN не подключён. Сначала подключите его, иначе будет разрешён ваш настоящий IP.')
t('e_setupfirst', 'Set your VPN server first.', 'اول سرور VPN خود را تنظیم کنید.', '请先设置您的 VPN 服务器。', 'Сначала укажите сервер VPN.')
t('e_denied', 'Not allowed. Use an administrator account (group sudo or wheel).', 'اجازه ندارید. از حساب مدیر، عضو گروه sudo یا wheel، استفاده کنید.', '没有权限。请使用管理员账户（sudo 或 wheel 组）。', 'Нет доступа. Используйте учётную запись администратора (группа sudo или wheel).')
t('e_noservice', 'The service is not running. Start it with: sudo systemctl start vpn-killswitch', 'سرویس در حال اجرا نیست. آن را با این فرمان اجرا کنید:\n\u2066sudo systemctl start vpn-killswitch\u2069', '服务未运行。请用以下命令启动：sudo systemctl start vpn-killswitch', 'Служба не запущена. Запустите её командой: sudo systemctl start vpn-killswitch')
t('e_autostart', 'The settings were saved, but starting with the system could not be changed: {0}', 'تنظیمات ذخیره شد، اما تغییر اجرای خودکار ناموفق بود: {0}', '设置已保存，但无法更改随系统启动：{0}', 'Настройки сохранены, но изменить автозапуск не удалось: {0}')

# ---- updates, project, donate
t('t_support', 'Updates and support', 'به‌روزرسانی و پشتیبانی', '更新与支持', 'Обновления и поддержка')
t('g_update', 'New update', 'به‌روزرسانی جدید', '新版本更新', 'Новое обновление')
t('u_version', 'Installed version: {0}', 'نسخهٔ نصب‌شده: {0}', '已安装版本：{0}', 'Установленная версия: {0}')
t('u_last', 'Last check: {0}', 'آخرین بررسی: {0}', '上次检查：{0}', 'Последняя проверка: {0}')
t('u_idle', 'Updates have not been checked yet.', 'هنوز به‌روزرسانی بررسی نشده است.', '尚未检查更新。', 'Обновления ещё не проверялись.')
t('u_checking', 'Checking for updates...', 'در حال بررسی به‌روزرسانی...', '正在检查更新...', 'Проверка обновлений...')
t('u_latest', 'You have the latest version.', 'آخرین نسخه را دارید.', '您使用的是最新版本。', 'У вас последняя версия.')
t('u_none', 'No version has been published yet.', 'هنوز نسخه‌ای منتشر نشده است.', '尚未发布任何版本。', 'Опубликованных версий пока нет.')
t('u_new', 'Update {0} is available.', 'به‌روزرسانی {0} آماده است.', '有可用更新：{0}。', 'Доступно обновление {0}.')
t('u_patch', 'Patch {0} is available.', 'وصلهٔ (patch) {0} آماده است.', '有可用补丁：{0}。', 'Доступно исправление {0}.')
t('u_download', 'Downloading...', 'در حال دانلود...', '正在下载...', 'Загрузка...')
t('u_install', 'Installing. The app restarts by itself.', 'در حال نصب؛ برنامه خودش دوباره اجرا می‌شود.', '正在安装，程序会自动重新启动。', 'Идёт установка. Программа перезапустится сама.')
t('u_failed', 'The update failed: {0}', 'به‌روزرسانی ناموفق بود: {0}', '更新失败：{0}', 'Не удалось обновить: {0}')
t('u_badsig', 'The update was rejected because its signature is not valid.', 'به‌روزرسانی رد شد، چون امضای آن معتبر نیست.', '更新已被拒绝，因为其签名无效。', 'Обновление отклонено: подпись недействительна.')
t('u_badfile', 'The update was rejected because the downloaded file does not match.', 'به‌روزرسانی رد شد، چون فایل دانلودشده با فایل اصلی مطابقت ندارد.', '更新已被拒绝，因为下载的文件不匹配。', 'Обновление отклонено: загруженный файл не совпадает с исходным.')
t('u_needvpn', 'Connect the VPN first. Updates are fetched only through the VPN.', 'اول VPN را وصل کنید. به‌روزرسانی فقط از طریق VPN دریافت می‌شود.', '请先连接 VPN。更新只会通过 VPN 获取。', 'Сначала подключите VPN. Обновления загружаются только через VPN.')
t('u_notes', 'What is new', 'تغییرات این نسخه', '更新内容', 'Что нового')
t('b_checkupd', 'Check for updates', 'بررسی به‌روزرسانی', '检查更新', 'Проверить обновления')
t('b_install', 'Install now', 'نصب', '立即安装', 'Установить')
t('b_download', 'Download page', 'صفحهٔ دانلود', '下载页面', 'Страница загрузки')
t('c_CheckUpdates', 'Check for updates automatically', 'بررسی خودکار به‌روزرسانی', '自动检查更新', 'Проверять обновления автоматически')
t('c_AutoInstallUpdates', 'Install updates automatically', 'نصب خودکار به‌روزرسانی', '自动安装更新', 'Устанавливать обновления автоматически')
t('n_newver', 'New update', 'به‌روزرسانی جدید', '新版本更新', 'Новое обновление')
t('n_updated', 'Updated to version {0}', 'به نسخهٔ {0} به‌روزرسانی شد', '已更新到版本 {0}', 'Обновлено до версии {0}')
t('g_project', 'Project on GitHub', 'پروژه در GitHub', 'GitHub 项目', 'Проект на GitHub')
t('p_text', 'Source code, help and new versions.', 'سورس برنامه، راهنما و نسخه‌های جدید.', '源代码、帮助和新版本。', 'Исходный код, справка и новые версии.')
t('b_project', 'Open GitHub', 'باز کردن GitHub', '打开 GitHub', 'Открыть GitHub')
t('b_bug', 'Report a problem', 'گزارش مشکل', '报告问题', 'Сообщить о проблеме')
t('g_donate', 'Donate', 'حمایت مالی', '捐赠', 'Поддержать проект')
t('d_text', 'If this app helps you, you can support its development.', 'اگر این برنامه به کارتان می‌آید، می‌توانید از توسعهٔ آن حمایت کنید.', '如果本程序对您有帮助，欢迎支持它的开发。', 'Если программа вам полезна, вы можете поддержать её развитие.')
t('d_warn', 'Send only on the network shown. A crypto payment cannot be undone.', 'فقط روی همان شبکهٔ نوشته‌شده بفرستید. پرداخت رمزارز برگشت‌پذیر نیست.', '请仅通过所示网络发送。加密货币付款无法撤销。', 'Отправляйте только в указанной сети. Перевод криптовалюты нельзя отменить.')
t('b_copy', 'Copy', 'کپی', '复制', 'Копировать')
t('d_copied', 'Copied', 'کپی شد', '已复制', 'Скопировано')

NAMES = {'en': 'English', 'fa': 'فارسی', 'zh': '简体中文', 'ru': 'Русский'}
bad = []
PRODUCT = re.compile(r'VPN Kill Switch|Kill Switch|VPN|IPv[46]|IP|LAN|Windows|OK|sudo systemctl start vpn-killswitch|sudo|wheel|split routing|GitHub|patch|\{\d\}|\\n')
for k, d in S.items():
    ph = {l: sorted(re.findall(r'\{\d\}', x)) for l, x in d.items()}
    if len(set(map(str, ph.values()))) != 1: bad.append((k, 'placeholders', ph))
    if len({x.count('\n') for l, x in d.items() if k != 'e_noservice'}) > 1: bad.append((k, 'line breaks'))
    for l, x in d.items():
        rest = PRODUCT.sub('', x)
        if l == 'fa':
            if re.search('[يك٠-٩]', x): bad.append((k, 'Arabic letters in Persian'))
            if re.search(r'[A-Za-z]{2,}', rest): bad.append((k, l, 'Latin', rest))
            if re.search(r' (می|نمی) ', x): bad.append((k, 'missing half-space', x))
        if l in ('zh', 'ru') and re.search(r'[A-Za-z]', rest): bad.append((k, l, 'Latin', rest))
        if l == 'zh' and re.search(r'[\u3040-\u30ff]', x): bad.append((k, 'Japanese'))
        if x != x.strip() or '  ' in x.replace('   ', ''): bad.append((k, l, 'spaces'))
if bad:
    for b in bad: print('PROBLEM', *b)
    sys.exit(1)
out = {'names': NAMES, 'strings': S}
with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'lang.json'), 'w', encoding='utf-8') as f:
    json.dump(out, f, ensure_ascii=False, indent=1)
print(len(S), 'texts x', len(L), 'languages: ok')
