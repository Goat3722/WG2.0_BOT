"""Публичные DNS-серверы для роутера, телефона и браузера."""

# (название, хост, основной, запасной, пометка)
DOT = [
    ("Google", "dns.google", "8.8.8.8", "8.8.4.4", ""),
    ("Cloudflare", "one.one.one.one", "1.1.1.1", "1.0.0.1", ""),
    ("OpenDNS", "dns.opendns.com", "208.67.222.222", "208.67.220.220", ""),
    ("DNS.SB", "dot.sb", "185.222.222.222", "45.11.45.11", ""),
    ("AdGuard DNS", "dns.adguard-dns.com", "94.140.14.14", "94.140.15.15", "режет рекламу и трекеры"),
    ("Quad9", "dns.quad9.net", "9.9.9.9", "149.112.112.112", "блокирует вредоносные сайты"),
]
# (название, ссылка, пометка)
DOH = [
    ("Google", "https://dns.google/dns-query", ""),
    ("Cloudflare", "https://cloudflare-dns.com/dns-query", ""),
    ("DNS.SB (Москва)", "https://ru-mow.doh.sb/dns-query", "сервер в Москве, отклик меньше"),
    ("OpenDNS", "https://doh.opendns.com/dns-query", ""),
    ("AdGuard DNS", "https://dns.adguard-dns.com/dns-query", "режет рекламу и трекеры"),
    ("Quad9", "https://dns.quad9.net/dns-query", "блокирует вредоносные сайты"),
]
# (название, основной, запасной)
PLAIN = [
    ("Google", "8.8.8.8", "8.8.4.4"), ("Cloudflare", "1.1.1.1", "1.0.0.1"),
    ("Quad9", "9.9.9.9", "149.112.112.112"), ("Quad9 без фильтра", "9.9.9.10", "149.112.112.10"),
    ("OpenDNS", "208.67.222.222", "208.67.220.220"), ("AdGuard", "94.140.14.14", "94.140.15.15"),
    ("Comodo", "8.26.56.26", "8.20.247.20"), ("Control D", "76.76.2.0", "76.76.10.0"),
    ("CleanBrowsing", "185.228.168.9", "185.228.169.9"),
    ("Яндекс", "77.88.8.8", "77.88.8.1"), ("Яндекс Безопасный", "77.88.8.88", "77.88.8.2"),
]


def catalog() -> dict:
    return {"dot": [dict(zip(("name", "host", "ip", "ip2", "note"), row)) for row in DOT],
            "doh": [dict(zip(("name", "url", "note"), row)) for row in DOH],
            "plain": [dict(zip(("name", "ip", "ip2"), row)) for row in PLAIN]}
