# -*- coding: utf-8 -*-
"""
국외출장 안전·건강 안내 페이지 자동 갱신 프로그램

- 외교부·질병관리청 공공데이터 API 6종을 불러 template.html 에 데이터를 넣고 site/index.html 을 만듭니다.
- 인증키는 환경변수 DATA_GO_KR_KEY 로 받습니다(GitHub Secrets).
- 한 API가 실패하면 data/trip-data.json 에 남아 있는 직전 데이터를 그대로 씁니다(기준일도 직전 날짜 그대로).
- 모든 API가 실패하면 실행을 '실패'로 끝내 메일 알림이 가게 하고, 페이지는 이전 상태를 유지합니다.
- 시험용: python scripts/update.py --from-dir 폴더  (저장해 둔 API 응답 파일로 실행)
"""
import glob, html, json, os, re, sys, time, datetime, collections, unicodedata, urllib.request, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = datetime.timezone(datetime.timedelta(hours=9))
TODAY = datetime.datetime.now(KST).date()

API = {
    'alarm':      ('https://apis.data.go.kr/1262000/TravelAlarmService2/getTravelAlarmList2', {'returnType': 'JSON'}, 300),
    'special':    ('https://apis.data.go.kr/1262000/SptravelWarningServiceV2/getSptravelWarningListV2', {'returnType': 'JSON'}, 300),
    'embassy':    ('https://apis.data.go.kr/1262000/EmbassyService2/getEmbassyList2', {'returnType': 'JSON'}, 500),
    'quarantine': ('https://apis.data.go.kr/1790387/QuarantineRegion/NationDisease', {'resType': '2'}, 500),
    'notice':     ('https://apis.data.go.kr/1262000/CountryHistoryService2/getCountryHistoryList2', {'returnType': 'JSON'}, 300),
    'contact':    ('https://apis.data.go.kr/1262000/LocalContactService2/getLocalContactList2', {'returnType': 'JSON'}, 300),
}
OFFLINE = {'alarm': '1_*.json', 'special': '2_*.json', 'embassy': '4_*.json', 'quarantine': '5*.json', 'notice': '6*.json', 'contact': '7*.json'}


def load(p):
    with open(os.path.join(ROOT, p), encoding='utf-8') as f:
        return json.load(f)


def warn(msg):
    """GitHub 실행 화면에 노란 주의로 표시됩니다."""
    print('::warning::' + msg)


def items_of(resp):
    r = resp.get('response', resp)
    code = str((r.get('header') or {}).get('resultCode', ''))
    if code not in ('0', '00'):
        raise RuntimeError('API 오류: %s %s' % (code, (r.get('header') or {}).get('resultMsg')))
    body = r.get('body') or {}
    it = body.get('items') or []
    if isinstance(it, dict):
        it = it.get('item') or []
    if isinstance(it, dict):
        it = [it]
    return it, int(body.get('totalCount') or len(it))


def fetch(name, key):
    url, extra, rows = API[name]
    out, page = [], 1
    while True:
        q = dict(extra, serviceKey=key, numOfRows=rows, pageNo=page)
        req = urllib.request.Request(url + '?' + urllib.parse.urlencode(q), headers={'User-Agent': 'Mozilla/5.0'})
        for wait in (10, 30, 60, None):          # 실패하면 간격을 늘려 모두 4번 시도
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    it, total = items_of(json.loads(r.read().decode('utf-8')))
                break
            except Exception:
                if wait is None:
                    raise
                time.sleep(wait)
        out += it
        if not it or len(out) >= total or page > 20:
            if not out or len(out) < total:                  # 일부만 받으면 '경보 없음'으로 잘못 보일 수 있어 실패로 처리
                raise RuntimeError('전체 %d건 중 %d건만 받음' % (total, len(out)))
            return out
        page += 1


def read_offline(name, folder):
    out = []
    for f in sorted(glob.glob(os.path.join(folder, OFFLINE[name]))):
        with open(f, encoding='utf-8') as fh:
            out += items_of(json.load(fh))[0]
    if not out:
        raise RuntimeError('파일 없음: ' + OFFLINE[name])
    return out


U = lambda s: html.unescape(html.unescape(s)).strip() if isinstance(s, str) else s
clean = lambda s: re.sub(r'\s+', ' ', U(s) or '').strip()


def tel(s):
    s = clean(s)
    return '' if s in ('', '.', '-') else s


# ── 전화번호 정리 ────────────────────────────────────────────────
# 공공데이터의 번호는 적는 방식이 제각각이라 '+국가번호-번호'로 통일합니다(보이는 번호 = 걸리는 번호).
CODES = set("""1 7 20 27 30 31 32 33 34 36 39 40 41 43 44 45 46 47 48 49 51 52 53 54 55 56 57 58 60 61 62 63 64 65 66 81 82 84 86
90 91 92 93 94 95 98 211 212 213 216 218 220 221 222 223 224 225 226 227 228 229 230 231 232 233 234 235 236 237 238 239 240 241 242
243 244 245 246 248 249 250 251 252 253 254 255 256 257 258 260 261 262 263 264 265 266 267 268 269 290 291 297 298 299 350 351 352 353
354 355 356 357 358 359 370 371 372 373 374 375 376 377 378 380 381 382 383 385 386 387 389 420 421 423 500 501 502 503 504 505 506 507
508 509 590 591 592 593 594 595 596 597 598 599 670 672 673 674 675 676 677 678 679 680 681 682 683 685 686 687 688 689 690 691 692 850
852 853 855 856 880 886 960 961 962 963 964 965 966 967 968 970 971 972 973 974 975 976 977 992 993 994 995 996 998""".split())
KEEP0 = {'39', '378', '225', '229', '241', '242'}       # 국가번호 뒤의 0을 그대로 누르는 나라
CALLCENTER = {'+82232100404', '+82267470404'}           # 서울의 24시간 콜센터(공관 자체 번호가 아님)


def phone(raw, home):
    """(보이는 번호, 거는 번호)를 돌려줍니다. home은 공관이 있는 나라의 국가번호."""
    t = unicodedata.normalize('NFKC', raw or '')
    t = re.sub(r'[가-힣]+', ' ', t)                       # +95(국가번호)-1(지역번호)-… 의 설명 글자
    t = re.split(r'[,;/~]', t)[0]                        # 여러 번호면 첫 번호
    t = re.sub(r'\(\s*0\s*\)', ' ', t)                   # +84-(0)24 → +84-24
    g = re.findall(r'\d+', t)
    if len(''.join(g)) < 6:
        return '', ''
    intl = bool(re.match(r'\s*[(\[]?\s*\+|\s*\(\s*[1-9]', t))
    if g[0] in CODES and (intl or g[0] in (home, '82')):
        cc, rest = g[0], g[1:]
    elif intl or (home and g[0].startswith(home) and not g[0].startswith('0')):
        cc = next((g[0][:n] for n in (3, 2, 1) if g[0][:n] in CODES), '')
        if not cc:
            return '', ''
        rest = [g[0][len(cc):]] + g[1:]
    elif g[0] == '02' and ''.join(g[1:]) in ('32100404', '67470404'):
        cc, rest = '82', ['2'] + g[1:]                   # 국내식으로 적힌 콜센터 번호
    elif home:
        cc, rest = home, g                               # 현지식으로 적힌 번호
    else:
        return '', ''
    if rest and cc not in KEEP0:
        rest[0] = re.sub(r'^0', '', rest[0])             # 해외에서 걸 때 빼야 하는 앞자리 0
    rest = [x for x in rest if x]
    dial = '+' + cc + ''.join(rest)
    return ('+' + '-'.join([cc] + rest), dial) if 8 <= len(dial) <= 16 else ('', '')


DIAL = dict(re.findall(r'([A-Z]{2})(\d+)', """
AD376 AE971 AF93 AG1 AI1 AL355 AM374 AO244 AR54 AT43 AU61 AW297 AZ994 BA387 BB1 BD880 BE32 BF226 BG359 BH973 BI257 BJ229
BL590 BM1 BN673 BO591 BR55 BS1 BT975 BW267 BY375 BZ501 CA1 CD243 CF236 CG242 CH41 CI225 CK682 CL56 CM237 CN86 CO57 CR506 CU53
CV238 CY357 CZ420 DE49 DJ253 DK45 DM1 DO1 DZ213 EC593 EE372 EG20 ER291 ES34 ET251 FI358 FJ679 FM691 FR33 GA241 GB44 GD1 GE995
GF594 GH233 GM220 GN224 GP590 GQ240 GR30 GT502 GW245 GY592 HK852 HN504 HR385 HT509 HU36 ID62 IE353 IL972 IN91 IQ964 IR98
IS354 IT39 JM1 JO962 JP81 KE254 KG996 KH855 KI686 KM269 KN1 KW965 KZ7 LA856 LB961 LC1 LI423 LK94 LR231 LS266 LT370 LU352
LV371 LY218 MA212 MC377 MD373 ME382 MF590 MG261 MH692 MK389 ML223 MM95 MN976 MQ596 MR222 MT356 MU230 MV960 MW265 MX52 MY60
MZ258 NA264 NC687 NE227 NG234 NI505 NL31 NO47 NP977 NR674 NU683 NZ64 OM968 PA507 PE51 PF689 PG675 PH63 PK92 PL48 PR1 PS970
PT351 PW680 PY595 QA974 RE262 RO40 RS381 RU7 RW250 SA966 SB677 SC248 SD249 SE46 SG65 SI386 SK421 SL232 SM378 SN221 SO252
SR597 SS211 ST239 SV503 SX1 SY963 SZ268 TC1 TD235 TG228 TH66 TJ992 TK690 TL670 TM993 TN216 TO676 TR90 TT1 TV688 TW886 TZ255
UA380 UG256 US1 UY598 UZ998 VC1 VE58 VG1 VI1 VN84 VU678 WF681 WS685 XK383 YE967 YT262 ZA27 ZM260 ZW263"""))
# 다른 나라에 있는 공관이 맡는 곳(겸임·임시 이전) — 국가번호가 달라도 정상
ABROAD = {('NA', '244'), ('LY', '216'), ('SD', '20'), ('AF', '974'), ('YE', '966'), ('XK', '43'), ('PS', '972'), ('CN', '852')}


def code_of(dial):
    return next((dial[1:1 + n] for n in (3, 2, 1) if dial[1:1 + n] in CODES), '')


# ── 여행경보: 나라 대부분에 해당하는 단계 ─────────────────────────
WHOLE = re.compile(r'^(전|모든)\s*지역$')
REST = re.compile(r'제외한?\s*(전\s*)?지역|제외\s*전\s*지역|이외\s*(의\s*)?지역|외\s*전\s*(지역|역)')
BASE_FIX = {'CY': None}      # 사이프러스: 남부(1단계)와 북부(2단계)가 비슷해 '대부분 지역'을 정하지 않음


def base_level(c):
    """0~4, 'sp'(특별여행주의보), None(지역별로 달라 하나로 말할 수 없음)"""
    if c['iso'] in BASE_FIX:
        return BASE_FIX[c['iso']]
    rs, sp = c['alarm']['regions'], (c.get('special') or {}).get('note') or ''
    plain = lambda z: re.sub(r'\([^)]*\)', '', z)
    whole = [r['level'] for r in rs if WHOLE.match(r['area'])]
    if whole:
        return max(whole)
    if WHOLE.match(sp):
        return 'sp'
    rest = [r['level'] for r in rs if REST.search(plain(r['area']))]
    if rest:
        return min(rest)
    if sp and REST.search(plain(sp)):
        return 'sp'
    if not rs:
        return None if sp else 0             # 특별여행주의보만 일부 지역에 있으면 나머지 단계를 알 수 없음
    return 0 if len({r['level'] for r in rs}) == 1 else None


def build(raw, prev):
    C = collections.OrderedDict()

    def get(iso, ko=None, en=None):
        iso = (iso or '').upper()
        if not iso:
            return None
        c = C.setdefault(iso, {'iso': iso, 'ko': ko, 'en': en, 'alarm': {'level': 0, 'partial': False, 'regions': []},
                               'special': None, 'map': '', 'notices': [], 'embassy': [], 'diseases': []})
        c['ko'] = c['ko'] or ko
        c['en'] = c['en'] or en
        return c

    name2iso = {}
    for k in ('alarm', 'special', 'embassy', 'notice'):
        for x in raw.get(k) or []:
            if x.get('country_iso_alp2'):
                name2iso[clean(x.get('country_nm'))] = x['country_iso_alp2'].upper()
    alias = load('config/name_alias.json')

    for x in raw['alarm']:
        c = get(x.get('country_iso_alp2'), clean(x.get('country_nm')), clean(x.get('country_eng_nm')))
        if not c:
            continue
        c['alarm']['regions'].append({'level': int(x.get('alarm_lvl') or 0), 'area': clean(x.get('remark')) or '전 지역',
                                      '_t': clean(x.get('region_ty'))})
        c['map'] = c['map'] or (x.get('dang_map_download_url') or '')
    for c in C.values():
        r = c['alarm']['regions']
        r.sort(key=lambda z: -z['level'])
        c['alarm']['level'] = max([z['level'] for z in r] or [0])
        c['alarm']['partial'] = bool(r) and all(z['_t'] == '일부' for z in r)
        for z in r:
            z.pop('_t', None)

    for x in raw['special']:
        c = get(x.get('country_iso_alp2'), clean(x.get('country_nm')), clean(x.get('country_eng_nm')))
        if not c:
            continue
        c['map'] = c['map'] or (x.get('dang_map_download_url') or '')
        if x.get('evacuate_rcmnd_remark'):
            c['special'] = {'note': clean(x['evacuate_rcmnd_remark'])}

    cut = (TODAY - datetime.timedelta(days=365 * 3)).isoformat()
    seen = set()
    for x in sorted(raw['notice'], key=lambda z: z.get('wrt_dt') or '', reverse=True):
        if (x.get('wrt_dt') or '') < cut:
            continue
        c = get(x.get('country_iso_alp2'), clean(x.get('country_nm')), clean(x.get('country_eng_nm')))
        if not c or len(c['notices']) >= 3 or (c['iso'], x.get('hist_id')) in seen:
            continue
        seen.add((c['iso'], x.get('hist_id')))
        url = clean(x.get('file_download_url')).split(',')[0]        # 첨부가 여러 개면 주소가 쉼표로 붙어 옴 → 첫 파일
        c['notices'].append({'title': clean(x.get('title')), 'date': x.get('wrt_dt') or '', 'url': url})

    for x in raw['embassy']:
        c = get(x.get('country_iso_alp2'), clean(x.get('country_nm')), clean(x.get('country_eng_nm')))
        if not c or any(e['cd'] == x.get('embassy_cd') for e in c['embassy']):
            continue
        e = {'cd': x.get('embassy_cd'), 'name': clean(x.get('embassy_kor_nm')), 'type': clean(x.get('embassy_ty_cd_nm')),
             'addr': clean(x.get('emblgbd_addr')), 'tel': tel(x.get('tel_no')), 'emg': tel(x.get('urgency_tel_no'))}
        c['embassy'].append(e)
    for c in C.values():
        for e in c['embassy']:
            e.pop('cd', None)

    dz = load('config/diseases.json')
    dmap = {v['name']: k for k, v in dz.items()}
    dmap.update({'뎅기열': 'dengue', '엠폭스(원숭이두창)': 'mpox', '콜레라': 'cholera', '폴리오': 'polio', '홍역': 'measles', '황열': 'yellowfever',
                 '지카바이러스': 'zika', '치쿤구니야열': 'chikungunya', '크리미안 콩고 출혈열': 'cchf', '라싸열': 'lassa',
                 '에볼라바이러스병': 'ebola', '동물인플루엔자인체감염증': 'avianflu', '중동호흡기증후군': 'mers', '페스트': 'plague',
                 '마버그열': 'marburg', '니파바이러스 감염증': 'nipah'})
    today = TODAY.isoformat()
    unknown = collections.Counter()
    for x in raw['quarantine']:
        if x.get('useYn') != 'Y' or not (x.get('srvlncBgngYmd', '') <= today <= x.get('srvlncEndYmd', '0')):
            continue
        d, nm = clean(x.get('ovseaIcdKornNm')), clean(x.get('ntnNm'))
        key = dmap.get(d)
        iso = name2iso.get(nm) or alias.get(nm)
        if not key or key not in dz or not iso:
            unknown[(nm if not iso else '') + '/' + (d if not key else '')] += 1
            continue
        c = get(iso, nm)
        if key not in c['diseases']:
            c['diseases'].append(key)
    if unknown:
        print('[알림] 연결하지 못한 검역 자료(국가명/질환명):', dict(unknown))
    return list(C.values())


# ── 외교부 현지연락처(글로 된 자료): 공관 긴급번호 대조와 현지 신고 번호 확인 ──
def plain(s):
    """두 번 감싼 HTML을 줄 단위 글자로 풉니다."""
    s = html.unescape(html.unescape(s or ''))
    s = re.sub(r'(?is)<(style|script)[^>]*>.*?</\1>|<!--.*?-->', '', s)
    s = re.sub(r'(?i)<br\s*/?>|</(p|div|li|tr|td|th|h\d|table|ul|ol)>', '\n', s)
    s = html.unescape(re.sub(r'<[^>]+>', '', s)).replace('\xa0', ' ').replace('\u200b', '').replace('\ufeff', '')
    return '\n'.join(x for x in (re.sub(r'[ \t]+', ' ', l).strip() for l in s.split('\n')) if x)


def digits(s):
    return re.sub(r'\D', '', re.sub(r'\(\s*0\s*\)', '', s))


def mission_emg(text, embs, iso):
    """{공관 이름: [보이는 번호, 거는 번호] 또는 'CC'(근무시간 외에는 영사안전콜센터가 받는 곳)}"""
    head = re.split(r'(?m)^.{0,8}(?:주재국\s*(?:긴급\s*)?신고|겸임국\s*신고|현지\s*긴급|의료기관)', re.sub(r'https?://\S+', ' ', text))[0]
    home, out, lines = DIAL.get(iso, ''), {}, head.split('\n')
    cur = embs[0] if len(embs) == 1 else next((e for e in embs if e['type'].startswith('대사관')), None)
    for i, l in enumerate(lines):
        hit = next((e for e in embs if len(e['telH']) > 8 and e['telH'][-7:] in digits(l)), None)
        if hit:
            cur = hit
        elif len(embs) > 1 and re.search(r'총영사관|분관|출장소|대표부|대표사무소', l) and not re.search(r'\d{3}', l):
            cur = None                                   # 다른 공관 칸이 시작됨 → 대표번호가 나올 때까지 보류
        if not cur or not re.search(r'긴급|비상|당직|근무시간\s*외|영사(?:안전)?콜센터|사건\s*[·‧ㆍ.]?\s*사고', l) or ('대표번호' in l and '긴급' not in l):
            continue
        src = re.sub(r'24\s*시간|365\s*일|\d{1,2}:\d{2}|\d+\s*시(?!\d)', ' ', l)
        if len(digits(src)) < 7 and i + 1 < len(lines) and not re.search(r'대표|주소|팩스|메일', lines[i + 1]):
            src += ' : ' + lines[i + 1]                  # 번호가 다음 줄에 있는 경우
        if '콜센터' in l or any(c in digits(src) for c in ('32100404', '67470404')):
            out.setdefault(cur['name'], 'CC')
        if '콜센터' in l and '긴급연락처' not in l:
            continue
        for part in re.split(r'/|또는', src.rsplit(':', 1)[-1] if ':' in src else re.sub(r'^[^\d+(]*', '', src)):
            show, dial = phone(part, home)
            if dial and dial not in CALLCENTER and (code_of(dial) == home or (iso, code_of(dial)) in ABROAD) and out.get(cur['name'], 'CC') == 'CC':
                out[cur['name']] = [show, dial]
    return out


def host_of(text, countries):
    """우리 공관이 없는 나라를 함께 맡는(겸임) 대사관의 나라 코드"""
    m = re.search(r'주\s*([가-힣]{2,12}?)\s*(?:한국|대한민국)?\s*대사관\s*(?:이|가|에서)?\s*(?:업무를\s*)?(?:겸임|관할)', text)
    if not m:
        return ''
    cand = [c for c in countries if c['embassy'] and c['embassy'][0]['type'].startswith('대사관') and (c['ko'].startswith(m[1]) or m[1].startswith(c['ko']))]
    cand.sort(key=lambda c: (c['ko'] != m[1], len(c['ko'])))
    return cand[0]['iso'] if cand else ''


def local_numbers(texts):
    """확인해 둔 현지 신고 번호(config/local_numbers.json). 외교부 자료에서 사라진 번호는 숨기고 알립니다."""
    cfg, out = load('config/local_numbers.json'), {}
    for iso, v in cfg['번호'].items():
        t = (texts or {}).get(iso)
        gone = [n for n in v if n and t and not (re.search(r'(?<!\d)%s(?!\d)' % digits(n), t) if len(digits(n)) < 7 else digits(n) in digits(t))]
        if gone:
            warn('%s: 외교부 현지연락처에서 신고 번호 %s이(가) 사라졌습니다. 화면에는 숨겼으니 config/local_numbers.json 을 확인해 주세요.' % (iso, ', '.join(gone)))
        out[iso] = ['' if n in gone else n for n in v]
    out.update(cfg['보충'])
    return {k: v for k, v in out.items() if any(v)}, cfg['참고']


def enrich(countries, today, texts=None, known=None):
    """공관 연락처 고치기·번호 정리, 대부분 지역의 경보 단계, 분기별 검역 목록을 붙입니다(여러 번 실행해도 결과가 같음).

    texts: 이번에 받은 현지연락처 {나라 코드: 글자}. known: 받지 못했을 때 쓸 직전 대조 결과(공관 긴급번호·겸임 대사관).
    """
    idx = {c['iso']: c for c in countries}
    cfg = load('config/embassy_overrides.json')
    ov, order = cfg.get('overrides') or {}, {'대사관': 0, '대표부': 1, '총영사관': 2}
    for c in countries:
        keep = []
        for e in c['embassy']:
            o = ov.get(e['name']) or {}
            if o.get('hide'):
                continue
            if '틀린값' in o and e['tel'] not in (o['틀린값'], o.get('tel'), phone(o.get('tel'), DIAL.get(c['iso'], ''))[0]):
                warn('%s: 공공데이터의 대표번호가 바뀌었습니다(%s). embassy_overrides.json 의 고친 값이 아직 필요한지 확인하세요.' % (e['name'], e['tel']))
            keep.append(dict(e, **{k: o[k] for k in ('addr', 'tel', 'emg') if k in o}))
        c['embassy'] = keep
    for a in cfg.get('add') or []:
        c = idx.get(a['iso'])
        if c and not any(e['name'] == a['name'] for e in c['embassy']):
            c['embassy'].append({k: a.get(k, '') for k in ('name', 'type', 'addr', 'tel', 'emg')})

    emg = {}
    for c in countries:
        home = DIAL.get(c['iso'], '')
        c['embassy'].sort(key=lambda e: (order.get(e['type'], 5), e['name']))
        for e in c['embassy']:
            e.pop('chk', None)
            for k, lab in (('tel', '대표'), ('emg', '긴급')):
                raw, (show, dial) = e[k], phone(e[k], home)
                if raw and not dial:
                    warn('%s: %s번호를 읽지 못했습니다(%s).' % (e['name'], lab, raw))
                if k == 'emg' and dial in CALLCENTER:
                    show = dial = ''                     # 공관 자체 긴급번호가 아니므로 화면에서 영사안전콜센터로 안내
                if dial and code_of(dial) != home and (c['iso'], code_of(dial)) not in ABROAD:
                    warn('%s: %s번호의 국가번호가 %s 것이 아닙니다(%s). 화면에는 숨겼으니 embassy_overrides.json 에서 고쳐 주세요.' % (e['name'], lab, c['ko'], raw))
                    show = dial = ''
                    e['chk'] = True
                e[k], e[k + 'H'] = show, dial
        if texts and c['iso'] in texts and c['embassy']:
            emg.update(mission_emg(texts[c['iso']], c['embassy'], c['iso']))
        c['alarm']['base'] = base_level(c)
        c['mofa'] = bool(c.get('map') or c['embassy'] or c['alarm']['regions'] or c.get('special'))

    if texts:
        info = {'emg': emg, 'by': {c['iso']: host_of(texts[c['iso']], countries) for c in countries if not c['embassy'] and c['iso'] in texts}}
    else:
        info = known or {}
    emg, by = info.get('emg') or {}, info.get('by') or {}
    dz, q, t = load('config/diseases.json'), load('config/quarantine.json'), today.isoformat()
    for c in countries:
        for e in c['embassy']:
            r = emg.get(e['name'])
            if r and not (ov.get(e['name']) or {}).get('emg'):        # 직접 확인해 고친 번호가 우선
                e['emg'], e['emgH'] = ('', '') if r == 'CC' else r
        c['area'], c['by'] = {}, '' if c['embassy'] else by.get(c['iso'], '')
    for iso, m in (q.get('지역지정') or {}).items():
        for k, a in m.items():
            if iso in idx and k in dz:
                if k not in idx[iso]['diseases']:
                    idx[iso]['diseases'].append(k)
                if a:
                    idx[iso]['area'][k] = a
    must = {}
    for k, m in (q.get('중점') or {}).items():
        for iso, a in m.items():
            must.setdefault(iso, []).append([k, a])
            if q['시작'] <= t <= q['끝'] and iso in idx and k in dz and k not in idx[iso]['diseases']:
                idx[iso]['diseases'].append(k)
    if t > (datetime.date.fromisoformat(q['끝']) - datetime.timedelta(days=7)).isoformat():
        warn('중점검역관리지역 목록(%s)의 적용 기간이 %s에 끝납니다. config/quarantine.json 을 새 분기 내용으로 고쳐 주세요.' % (q['기준'], q['끝']))
    return {'label': q['기준'], 'from': q['시작'], 'to': q['끝'], 'list': must}, info


def main():
    args = sys.argv[1:]
    folder = args[args.index('--from-dir') + 1] if '--from-dir' in args else None
    key = os.environ.get('DATA_GO_KR_KEY', '').strip()
    if not folder and not key:
        sys.exit('DATA_GO_KR_KEY(인증키)가 없습니다. GitHub Secrets 설정을 확인하세요.')

    prev_path = os.path.join(ROOT, 'data', 'trip-data.json')
    prev = load('data/trip-data.json') if os.path.exists(prev_path) else {}
    raw, updated, failed = {}, dict(prev.get('updated') or {}), []
    for name in API:
        try:
            raw[name] = read_offline(name, folder) if folder else fetch(name, key)
            updated[name] = TODAY.isoformat()
            print('[성공] %s %d건' % (name, len(raw[name])))
        except Exception as e:
            failed.append(name)
            warn('%s 자료를 받지 못해 직전 자료(%s)를 씁니다: %s' % (name, updated.get(name, '없음'), e))
    if len(failed) == len(API):
        sys.exit('모든 API 호출에 실패했습니다. 페이지는 이전 상태 그대로입니다. 잠시 뒤 Run workflow 로 다시 실행해 보세요.')
    if ('alarm' in failed or 'embassy' in failed) and not prev:
        sys.exit('필수 API(여행경보·재외공관) 호출에 실패했습니다. 해외 접속 차단 여부를 확인하세요.')
    for name in failed:
        raw[name] = None  # 아래에서 직전 데이터로 대체

    if all(raw.get(k) is not None for k in API):
        countries = build(raw, prev)
    else:
        # 일부 실패: 성공한 것만 새로 만들고, 실패한 항목은 직전 데이터에서 가져옴
        for k in API:
            raw[k] = raw[k] if raw[k] is not None else []
        countries = build(raw, prev) if raw['alarm'] or raw['embassy'] else []
        old = {c['iso']: c for c in prev.get('countries', [])}
        field = {'alarm': ['alarm', 'map'], 'special': ['special'], 'embassy': ['embassy'], 'quarantine': ['diseases'], 'notice': ['notices'], 'contact': []}
        idx = {c['iso']: c for c in countries}
        for iso, oc in old.items():
            if iso not in idx:
                idx[iso] = oc
                countries.append(oc)
        for name in failed:
            for iso, oc in old.items():
                for f in field[name]:
                    idx[iso][f] = oc.get(f)

    texts = {x.get('country_iso_alp2'): plain(x.get('contact_remark')) for x in raw['contact']} if raw.get('contact') else None
    keep_path = os.path.join(ROOT, 'data', 'contacts.json')                 # 현지연락처를 못 받은 날에 쓸 직전 대조 결과
    qcode, info = enrich(countries, TODAY, texts, load('data/contacts.json') if os.path.exists(keep_path) else None)
    local, note = local_numbers(texts)
    if texts:
        with open(keep_path, 'w', encoding='utf-8') as f:
            json.dump(info, f, ensure_ascii=False, indent=0)
    st = load('config/settings.json')
    for c in countries:
        c['mapImg'] = c['map'] if st.get('show_risk_map', True) and c.get('map') else ''
    contact = dict(st.get('contact') or {})
    contact['tel'], contact['telH'] = phone(contact.get('tel'), '82')      # 해외에서도 걸리게 +82 로 바꿔 넣음
    data = {'updated': updated, 'contact': contact, 'featured': st.get('featured', []), 'qcode': qcode,
            'local': local, 'localNote': note,
            'diseases': load('config/diseases.json'), 'countries': countries}

    os.makedirs(os.path.join(ROOT, 'data'), exist_ok=True)
    # 다음 실행 때 실패 대비용으로 저장(매일 기준일이 바뀌어 기록이 남으므로 60일 미활동 중지도 방지됨)
    with open(prev_path, 'w', encoding='utf-8') as f:
        json.dump(data, f, ensure_ascii=False, indent=0)

    tpl = open(os.path.join(ROOT, 'template.html'), encoding='utf-8').read()
    blob = json.dumps(data, ensure_ascii=False, separators=(',', ':')).replace('</', '<\\/')
    os.makedirs(os.path.join(ROOT, 'site'), exist_ok=True)
    with open(os.path.join(ROOT, 'site', 'index.html'), 'w', encoding='utf-8') as f:
        f.write(tpl.replace('__TRIP_DATA__', '\n' + blob + '\n'))
    # 오프라인·홈 화면 아이콘 파일 복사
    import shutil
    static = os.path.join(ROOT, 'static')
    if os.path.isdir(static):
        for f in os.listdir(static):
            shutil.copy(os.path.join(static, f), os.path.join(ROOT, 'site', f))
    print('[완료] 국가 %d곳, 실패 %s' % (len(countries), failed or '없음'))


if __name__ == '__main__':
    main()
