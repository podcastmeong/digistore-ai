#!/usr/bin/env python3
"""Repricing toko Digipus-ai mengikuti kurs USD/IDR pasar.
Pakai: python3 reprice-kurs.py <kurs_baru> [--commit]
- Membaca kurs lama dari RATE_IDR_USD di index.html.
- Menghitung ulang: RATE, lookup IDR2USD/USD2IDR, produk (en.pn/sp/id.pt/en.pt/id.ex/en.ex),
  tabel EN, data-tiers-en, sel ID app_b/app_p, price_p/tier_note, chatbot, demo Paket IDR, APK.
- Pembulatan: USD <$100 ke $1, >=$100 ke $10; IDR ke Rp500.
- Tanpa --commit: hanya menampilkan perubahan (dry run).
"""
import re, json, subprocess, sys

RATE_NEW = int(sys.argv[1])
COMMIT = '--commit' in sys.argv
PATH = 'index.html'

def mk(rate):
    def toUSD(idr):
        v = idr / rate
        return int(round(v/10)*10) if v >= 100 else int(round(v))
    def toIDR(usd):
        return int(round(usd*rate/500)*500)
    return toUSD, toIDR

s = open(PATH, encoding='utf-8').read()
RATE_OLD = int(re.search(r'RATE_IDR_USD=(\d+)', s).group(1))
if RATE_NEW == RATE_OLD:
    print(f'Kurs sama ({RATE_OLD}), tidak ada perubahan.')
    sys.exit(0)
toUSD_old, toIDR_old = mk(RATE_OLD)
toUSD, toIDR = mk(RATE_NEW)
def fu(n): return '$' + format(n, ',')
def fi(n): return 'Rp' + format(n, ',').replace(',', '.')

# lookup lama (dari file) untuk nilai old yang tepat
def parse_lookup(name):
    m = re.search(name + r'=\{([^}]*)\}', s)
    d = {}
    for part in m.group(1).split(','):
        k, v = part.split(':')
        d[float(k)] = int(v)
    return d
old_idr2usd = parse_lookup('IDR2USD')
old_usd2idr = parse_lookup('USD2IDR')
def ou_idr(a): return old_idr2usd.get(a, toUSD_old(a))
def nu_idr(a): return toUSD(a)
def oi_usd(u): return old_usd2idr.get(u, toIDR_old(u))
def ni_usd(u): return toIDR(u)

changes = []
def rep(old, new, cnt=1):
    global s
    if old in s:
        s = s.replace(old, new, cnt)
        changes.append(f'{old[:60]} -> {new[:60]}')
    else:
        changes.append(f'LEWAT (tidak ketemu): {old[:60]}')

# 1. RATE
rep(f'RATE_IDR_USD={RATE_OLD}', f'RATE_IDR_USD={RATE_NEW}')
# 2. IDR2USD lookup
keys = sorted(set(list(old_idr2usd.keys()) + [650000, 1100000, 1300000, 2100000, 2800000, 5800000, 6600000, 45000]))
new_idr2usd = {int(k): toUSD(int(k)) for k in keys}
s = re.sub(r'IDR2USD=\{[^}]*\}', 'IDR2USD={' + ','.join(f'{k}:{v}' for k, v in sorted(new_idr2usd.items())) + '}', s, count=1)
changes.append('IDR2USD dihitung ulang')
# 3. USD2IDR lookup
new_usd2idr = {k: toIDR(k) for k in old_usd2idr}
s = re.sub(r'USD2IDR=\{[^}]*\}', 'USD2IDR={' + ','.join(f'{k:g}:{v}' for k, v in sorted(new_usd2idr.items())) + '}', s, count=1)
changes.append('USD2IDR dihitung ulang')

# 4. PRODUCTS
i = s.find('const PRODUCTS = ['); j = s.find('[', i)
depth = 0; k = j
while k < len(s):
    c = s[k]
    if c == '"':
        k += 1
        while k < len(s) and s[k] != '"':
            if s[k] == '\\': k += 1
            k += 1
    elif c == '[': depth += 1
    elif c == ']':
        depth -= 1
        if depth == 0: break
    k += 1
prods = json.loads(s[j:k+1])
n_prod = 0
for x in prods:
    cur = x.get('cur'); p = x.get('p')
    en = x.get('en') or {}; idd = x.get('id') or {}
    if cur == 'IDR' and p is not None:
        nu = toUSD(p)
        if en.get('pn') is not None and en['pn'] != fu(nu):
            en['pn'] = fu(nu); n_prod += 1
        if x.get('sp') is not None and x['sp'] != nu:
            x['sp'] = nu; n_prod += 1
        ou = ou_idr(p)
        if ou != nu:
            for fld in ('pt', 'ex'):
                t = en.get(fld)
                if t and fu(ou) in t:
                    en[fld] = t.replace(fu(ou), fu(nu), 1); n_prod += 1
        # APK di id.pt/id.ex: Rp lama ($25) -> Rp baru
        oi_apk = oi_usd(25); ni_apk = ni_usd(25)
        if oi_apk != ni_apk:
            for fld in ('pt', 'ex'):
                t = idd.get(fld)
                if t and fi(oi_apk) in t:
                    idd[fld] = t.replace(fi(oi_apk), fi(ni_apk)); n_prod += 1
    elif cur == 'USD' and p is not None:
        oi = oi_usd(p); ni = ni_usd(p)
        oa = oi_usd(p + 25); na = ni_usd(p + 25)
        for fld in ('pt', 'ex'):
            t = idd.get(fld)
            if not t: continue
            t2 = t
            if oi != ni and fi(oi) in t2: t2 = t2.replace(fi(oi), fi(ni), 1)
            if oa != na and fi(oa) in t2: t2 = t2.replace(fi(oa), fi(na), 1)
            # APK flat +$25 (game/produk tanpa total APK)
            oi_apk = oi_usd(25); ni_apk = ni_usd(25)
            if oi_apk != ni_apk and fi(oi_apk) in t2: t2 = t2.replace(fi(oi_apk), fi(ni_apk))
            if t2 != t: idd[fld] = t2; n_prod += 1
    if p is None and x.get('pn'):
        amts = [int(a.replace('.', '')) for a in re.findall(r'Rp([\d\.]+)', x['pn'])]
        if amts:
            enpn = en.get('pn') or ''
            usds = re.findall(r'\$([\d,]+)', enpn)
            if len(usds) == len(amts):
                newen = enpn
                for a, u in zip(amts, usds):
                    ou = ou_idr(a); nu = toUSD(a)
                    if ou != nu:
                        newen = newen.replace('$' + u, fu(nu), 1)
                if newen != enpn: en['pn'] = newen; n_prod += 1
            for fld in ('pt', 'ex'):
                t = en.get(fld)
                if not t: continue
                t2 = t
                for a in amts:
                    ou = ou_idr(a); nu = toUSD(a)
                    if ou != nu and fu(ou) in t2:
                        t2 = t2.replace(fu(ou), fu(nu), 1)
                if t2 != t: en[fld] = t2; n_prod += 1
newarr = json.dumps(prods, ensure_ascii=False, separators=(',', ':'))
s = s[:j] + newarr + s[k+1:]
changes.append(f'PRODUK diubah: {n_prod} field')

# 5. I18N_EN tabel (hitung dari IDR)
idr_en = {
    'sewa_p1': (35000, '/mo'), 'sewa_p2': (59000, '/mo'), 'sewa_p3': (99000, '/mo'),
    'hd_b': (2800000, ''), 'hd_p': (6600000, ''),
    'buat_b': (2100000, ''), 'buat_p': (5800000, ''),
    'demo_b': (650000, ''), 'demo_p': (1100000, ''),
    'ms_b': (3000000, ''), 'ms_p': (10000000, ''), 'ms_bis': (100000000, ''),
    'mscab_b': (250000, ''), 'mscab_p': (500000, ''), 'mscab_bis': (1000000, ''),
    'mscus_b': (5000000, ''), 'mscus_p': (35000000, ''), 'mscus_bis': (100000000, ''),
    'mscuscab_b': (3000000, ''), 'mscuscab_p': (15000000, ''), 'mscuscab_bis': (30000000, ''),
    'sewams_b': (49000, '/mo'), 'sewams_p': (49000, '/mo'),
    'sewamscab_b': (119000, '/mo'), 'sewamscab_p': (119000, '/mo'),
}
for key, (idr, suf) in idr_en.items():
    ou = ou_idr(idr); nu = toUSD(idr)
    if ou == nu: continue
    # ganti $lama (dengan/ tanpa span) -> $baru, pertahankan suffix/span
    pat = re.compile(r'("' + key + r'":\s*")\$' + re.escape(format(ou, ',')) + r'(' + re.escape(suf) + r')')
    s2, n = pat.subn(r'\g<1>' + fu(nu) + r'\g<2>', s, count=1)
    if n:
        s = s2; changes.append(f'I18N_EN {key}: ${ou} -> ${nu}')
# sewa_card_price + duo_c2 + row_*_d + web_dibuat_1_d (EN)
rep('"sewa_card_price": "$' + format(ou_idr(35000), ',') + "–$" + format(ou_idr(99000), ',') + '/mo"',
    '"sewa_card_price": "$' + format(toUSD(35000), ',') + "–$" + format(toUSD(99000), ',') + '/mo"')
rep('websites built from $' + format(ou_idr(2100000), ',') + '.', 'websites built from $' + format(toUSD(2100000), ',') + '.')
rep('Basic $' + format(ou_idr(250000), ',') + '/branch, Professional $' + format(ou_idr(500000), ',') + '/branch, Bisnis $' + format(ou_idr(1000000), ',') + '/branch',
    'Basic $' + format(toUSD(250000), ',') + '/branch, Professional $' + format(toUSD(500000), ',') + '/branch, Bisnis $' + format(toUSD(1000000), ',') + '/branch')
rep('Basic $' + format(ou_idr(3000000), ',') + '/branch, Professional $' + format(ou_idr(15000000), ',') + '/branch, Bisnis $' + format(ou_idr(30000000), ',') + '/branch',
    'Basic $' + format(toUSD(3000000), ',') + '/branch, Professional $' + format(toUSD(15000000), ',') + '/branch, Bisnis $' + format(toUSD(30000000), ',') + '/branch')
rep('Monthly management-system rental: $' + format(ou_idr(49000), ',') + '/month + $' + format(ou_idr(119000), ',') + '/branch/month',
    'Monthly management-system rental: $' + format(toUSD(49000), ',') + '/month + $' + format(toUSD(119000), ',') + '/branch/month')
rep('Extra branch on the monthly management-system rental: +$' + format(ou_idr(119000), ',') + '/branch/month',
    'Extra branch on the monthly management-system rental: +$' + format(toUSD(119000), ',') + '/branch/month')
rep('our first rental customer (Professional $' + format(ou_idr(45000), ',') + '/mo)',
    'our first rental customer (Professional $' + format(toUSD(45000), ',') + '/mo)')

# 6. data-tiers-en (hitung dari data-tiers ID)
def conv_tiers_en(m):
    inner = m.group(1)
    parts = []
    for seg in inner.split(';'):
        tier, val = seg.split('|', 1)
        mm = re.match(r'\$([\d,]+)(/mo)?', val)
        if not mm: return m.group(0)
        # cari IDR padanan dari data-tiers (ID) — dipetakan lewat urutan tier di tag yang sama
        parts.append((tier, val))
    return m.group(0)
# pendekatan: ganti tiap data-tiers-en dengan menghitung dari data-tiers pasangannya
def fix_tiers(s):
    def repl(m):
        id_tiers = m.group(1); en_tiers = m.group(2)
        id_segs = id_tiers.split(';'); en_segs = en_tiers.split(';')
        out = []
        for id_seg, en_seg in zip(id_segs, en_segs):
            tier_id, val_id = id_seg.split('|', 1)
            tier_en, val_en = en_seg.split('|', 1)
            amt = int(re.search(r'Rp([\d\.]+)', val_id).group(1).replace('.', ''))
            suf = '/mo' if '/bln' in val_id else ''
            out.append(f'{tier_en}|{fu(toUSD(amt))}{suf}')
        return f'data-tiers="{id_tiers}" data-tiers-en="{";".join(out)}"'
    return re.sub(r'data-tiers="([^"]*)" data-tiers-en="([^"]*)"', repl, s)
s2 = fix_tiers(s)
if s2 != s:
    s = s2; changes.append('data-tiers-en dihitung ulang dari data-tiers')

# 7. sel tabel ID app_b/app_p (USD $39/$79 -> IDR baru)
rep('data-i18n="app_b">' + fi(oi_usd(39)) + '</td>', 'data-i18n="app_b">' + fi(toIDR(39)) + '</td>')
rep('data-i18n="app_p">' + fi(oi_usd(79)) + '</td>', 'data-i18n="app_p">' + fi(toIDR(79)) + '</td>')

# 8. price_p / tier_note
rep('aplikasi ' + fi(oi_usd(39)) + '/' + fi(oi_usd(79)) + ' sekali bayar (APK Android +' + fi(oi_usd(25)) + ')',
    'aplikasi ' + fi(toIDR(39)) + '/' + fi(toIDR(79)) + ' sekali bayar (APK Android +' + fi(toIDR(25)) + ')')
rep('management-system apps $' + format(ou_idr(3000000), ',') + '/$' + format(ou_idr(10000000), ',') + ' one-time (Bisnis from $' + format(ou_idr(100000000), ',') + '), custom Management System builds $' + format(ou_idr(5000000), ',') + '/$' + format(ou_idr(35000000), ',') + ' per type (Bisnis from $' + format(ou_idr(100000000), ',') + ')',
    'management-system apps $' + format(toUSD(3000000), ',') + '/$' + format(toUSD(10000000), ',') + ' one-time (Bisnis from $' + format(toUSD(100000000), ',') + '), custom Management System builds $' + format(toUSD(5000000), ',') + '/$' + format(toUSD(35000000), ',') + ' per type (Bisnis from $' + format(toUSD(100000000), ',') + ')')
rep('Management System rental is $' + format(ou_idr(49000), ',') + '/month + $' + format(ou_idr(119000), ',') + '/branch/month. Service prices start at $' + format(ou_idr(35000), ',') + '/month for rental, $' + format(ou_idr(650000), ',') + ' one-time for products.',
    'Management System rental is $' + format(toUSD(49000), ',') + '/month + $' + format(toUSD(119000), ',') + '/branch/month. Service prices start at $' + format(toUSD(35000), ',') + '/month for rental, $' + format(toUSD(650000), ',') + ' one-time for products.')
rep('versi Android APK: +' + fi(oi_usd(25)) + ' dari harga tier (game: +' + fi(oi_usd(25)) + ')',
    'versi Android APK: +' + fi(toIDR(25)) + ' dari harga tier (game: +' + fi(toIDR(25)) + ')')
rep('Management System apps are $' + format(ou_idr(3000000), ',') + '/$' + format(ou_idr(10000000), ',') + ' one-time (Bisnis from $' + format(ou_idr(100000000), ',') + '); extra branches (ready-made) are $' + format(ou_idr(250000), ',') + '/$' + format(ou_idr(500000), ',') + ' per branch one-time (Bisnis from $' + format(ou_idr(1000000), ',') + '); extra branches on the Kasir subscription are +$' + format(ou_idr(119000), ',') + '/branch/month.',
    'Management System apps are $' + format(toUSD(3000000), ',') + '/$' + format(toUSD(10000000), ',') + ' one-time (Bisnis from $' + format(toUSD(100000000), ',') + '); extra branches (ready-made) are $' + format(toUSD(250000), ',') + '/$' + format(toUSD(500000), ',') + ' per branch one-time (Bisnis from $' + format(toUSD(1000000), ',') + '); extra branches on the Kasir subscription are +$' + format(toUSD(119000), ',') + '/branch/month.')
rep('Custom Management System builds are $' + format(ou_idr(5000000), ',') + '/$' + format(ou_idr(35000000), ',') + ' per type (Bisnis from $' + format(ou_idr(100000000), ',') + '); custom branch implementation is $' + format(ou_idr(3000000), ',') + '/$' + format(ou_idr(15000000), ',') + ' per branch (Bisnis from $' + format(ou_idr(30000000), ',') + '); Management System rental is $' + format(ou_idr(49000), ',') + '/month + $' + format(ou_idr(119000), ',') + '/branch/month.',
    'Custom Management System builds are $' + format(toUSD(5000000), ',') + '/$' + format(toUSD(35000000), ',') + ' per type (Bisnis from $' + format(toUSD(100000000), ',') + '); custom branch implementation is $' + format(toUSD(3000000), ',') + '/$' + format(toUSD(15000000), ',') + ' per branch (Bisnis from $' + format(toUSD(30000000), ',') + '); Management System rental is $' + format(toUSD(49000), ',') + '/month + $' + format(toUSD(119000), ',') + '/branch/month.')

# 9. duo_c1 ID + row_app_d ID
rep('per tier ' + fi(oi_usd(39)) + '/' + fi(oi_usd(79)) + ', bisa ditambah APK Android +' + fi(oi_usd(25)) + '.',
    'per tier ' + fi(toIDR(39)) + '/' + fi(toIDR(79)) + ', bisa ditambah APK Android +' + fi(toIDR(25)) + '.')
rep('versi Android APK +' + fi(oi_usd(25)) + ' dari harga tier.', 'versi Android APK +' + fi(toIDR(25)) + ' dari harga tier.')

# 10. chatbot
rep('Building + Hosting + Domain <b>$' + format(ou_idr(2800000), ',') + '/$' + format(ou_idr(6600000), ',') + '</b>, Website Building <b>$' + format(ou_idr(2100000), ',') + '/$' + format(ou_idr(5800000), ',') + '</b>, Demo Website <b>$' + format(ou_idr(650000), ',') + '/$' + format(ou_idr(1100000), ',') + '</b>, Website Rental <b>$' + format(ou_idr(35000), ',') + '/$' + format(ou_idr(59000), ',') + '/$' + format(ou_idr(99000), ',') + '</b> per month.',
    'Building + Hosting + Domain <b>$' + format(toUSD(2800000), ',') + '/$' + format(toUSD(6600000), ',') + '</b>, Website Building <b>$' + format(toUSD(2100000), ',') + '/$' + format(toUSD(5800000), ',') + '</b>, Demo Website <b>$' + format(toUSD(650000), ',') + '/$' + format(toUSD(1100000), ',') + '</b>, Website Rental <b>$' + format(toUSD(35000), ',') + '/$' + format(toUSD(59000), ',') + '/$' + format(toUSD(99000), ',') + '</b> per month.')
rep('Aplikasi sekali bayar per tier: <b>Basic ' + fi(oi_usd(39)) + ', Professional ' + fi(oi_usd(79)) + '</b> — versi APK Android +' + fi(oi_usd(25)) + '.',
    'Aplikasi sekali bayar per tier: <b>Basic ' + fi(toIDR(39)) + ', Professional ' + fi(toIDR(79)) + '</b> — versi APK Android +' + fi(toIDR(25)) + '.')
rep('Rentang harga toko: aplikasi <b>' + fi(oi_usd(39)) + '/' + fi(oi_usd(79)) + '</b> sekali bayar (template spreadsheet ' + fi(oi_usd(14.99)) + '), eBook <b>' + fi(oi_usd(4.99)) + '–' + fi(oi_usd(9.99)) + '</b>, game mulai <b>' + fi(oi_usd(2.99)) + '</b>, kaos POD <b>' + fi(oi_usd(20.3)) + '</b>, jasa website <b>' + fi(650000) + '–' + fi(6600000) + '</b>.',
    'Rentang harga toko: aplikasi <b>' + fi(toIDR(39)) + '/' + fi(toIDR(79)) + '</b> sekali bayar (template spreadsheet ' + fi(toIDR(14.99)) + '), eBook <b>' + fi(toIDR(4.99)) + '–' + fi(toIDR(9.99)) + '</b>, game mulai <b>' + fi(toIDR(2.99)) + '</b>, kaos POD <b>' + fi(toIDR(20.3)) + '</b>, jasa website <b>' + fi(650000) + '–' + fi(6600000) + '</b>.')
rep('website services <b>$' + format(ou_idr(650000), ',') + '–$' + format(ou_idr(6600000), ',') + '</b>.',
    'website services <b>$' + format(toUSD(650000), ',') + '–$' + format(toUSD(6600000), ',') + '</b>.')
rep('+ Hosting + Domain packages $' + format(ou_idr(2800000), ',') + '/$' + format(ou_idr(6600000), ',') + ', Website Building $' + format(ou_idr(2100000), ',') + '/$' + format(ou_idr(5800000), ',') + ', Demo Website packages $' + format(ou_idr(650000), ',') + '/$' + format(ou_idr(1100000), ',') + ', and Website Rental $' + format(ou_idr(35000), ',') + '/$' + format(ou_idr(59000), ',') + '/$' + format(ou_idr(99000), ',') + ' per month',
    '+ Hosting + Domain packages $' + format(toUSD(2800000), ',') + '/$' + format(toUSD(6600000), ',') + ', Website Building $' + format(toUSD(2100000), ',') + '/$' + format(toUSD(5800000), ',') + ', Demo Website packages $' + format(toUSD(650000), ',') + '/$' + format(toUSD(1100000), ',') + ', and Website Rental $' + format(toUSD(35000), ',') + '/$' + format(toUSD(59000), ',') + '/$' + format(toUSD(99000), ',') + ' per month')

# 11. demo Paket IDR + order APK label
for usd in (29, 49, 79):
    rep(f"T('{fi(oi_usd(usd))}','${usd}')", f"T('{fi(toIDR(usd))}','${usd}')")
# sisa Rp lama APK -> Rp baru (label order + game pt)
s = s.replace(fi(oi_usd(25)), fi(toIDR(25)))

# validasi JS
scripts = re.findall(r'<script>(.*?)</script>', s, re.S)
ok = True
for sc in scripts:
    open('/tmp/check.js', 'w').write(sc)
    r = subprocess.run(['node', '--check', '/tmp/check.js'], capture_output=True, text=True)
    if r.returncode:
        ok = False
        print('JS ERROR:', r.stderr[:300])
print('JS valid:', ok)
print(f'Kurs {RATE_OLD} -> {RATE_NEW}. Perubahan teks: {len(changes)}')
for c in changes[:40]:
    print(' -', c)
if COMMIT and ok:
    open(PATH, 'w', encoding='utf-8').write(s)
    print('Ditulis ke index.html')
else:
    print('DRY RUN — tidak ditulis. Pakai --commit untuk menerapkan.')
