# -*- coding: utf-8 -*-
"""
국외출장 안전·건강 안내 페이지 자동 갱신 프로그램

- 외교부·질병관리청 공공데이터 API를 불러 template.html 에 데이터를 넣고 site/index.html 을 만듭니다.
- 인증키는 환경변수 DATA_GO_KR_KEY 로 받습니다(GitHub Secrets).
- 한 API가 실패하면 data/trip-data.json 에 남아 있는 직전 데이터를 그대로 씁니다.
- 시험용: python scripts/update.py --from-dir 폴더  (저장해 둔 API 응답 파일로 실행)
"""
import glob, html, json, os, re, sys, time, datetime, collections, urllib.request, urllib.parse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KST = datetime.timezone(datetime.timedelta(hours=9))
TODAY = datetime.datetime.now(KST).date()

API = {
    'alarm':      ('https://apis.data.go.kr/1262000/TravelAlarmService2/getTravelAlarmList2', {'returnType': 'JSON'}, 300),
    'special':    ('https://apis.data.go.kr/1262000/SptravelWarningServiceV2/getSptravelWarningListV2', {'returnType': 'JSON'}, 300),
    'embassy':    ('https://apis.data.go.kr/1262000/EmbassyService2/getEmbassyList2', {'returnType': 'JSON'}, 500),
    'quarantine': ('https://apis.data.go.kr/1790387/QuarantineRegion/NationDisease', {'resType': '2'}, 500),
    'notice':     ('https://apis.data.go.kr/1262000/CountryHistoryService2/getCountryHistoryList2', {'returnType': 'JSON'}, 300),
}
OFFLINE = {'alarm': '1_*.json', 'special': '2_*.json', 'embassy': '4_*.json', 'quarantine': '5*.json', 'notice': '6*.json'}


def load(p):
    with open(os.path.join(ROOT, p), encoding='utf-8') as f:
        return json.load(f)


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
        for attempt in range(3):
            try:
                with urllib.request.urlopen(req, timeout=60) as r:
                    data = json.loads(r.read().decode('utf-8'))
                break
            except Exception as e:
                if attempt == 2:
                    raise
                time.sleep(5)
        it, total = items_of(data)
        out += it
        if not it or len(out) >= total or page > 20:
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
        c['notices'].append({'title': clean(x.get('title')), 'date': x.get('wrt_dt') or '', 'url': x.get('file_download_url') or ''})

    ov = load('config/embassy_overrides.json').get('overrides') or {}
    order = {'대사관': 0, '대표부': 1, '총영사관': 2}
    for x in raw['embassy']:
        c = get(x.get('country_iso_alp2'), clean(x.get('country_nm')), clean(x.get('country_eng_nm')))
        if not c or any(e['cd'] == x.get('embassy_cd') for e in c['embassy']):
            continue
        e = {'cd': x.get('embassy_cd'), 'name': clean(x.get('embassy_kor_nm')), 'type': clean(x.get('embassy_ty_cd_nm')),
             'addr': clean(x.get('emblgbd_addr')), 'tel': tel(x.get('tel_no')), 'emg': tel(x.get('urgency_tel_no'))}
        o = ov.get(e['name']) or {}
        if o.get('hide'):
            continue
        e.update({k: v for k, v in o.items() if k in ('addr', 'tel', 'emg')})
        c['embassy'].append(e)
    for c in C.values():
        c['embassy'].sort(key=lambda e: order.get(e['type'], 5))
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
            print('[실패] %s: %s' % (name, e))
    if 'alarm' in failed or 'embassy' in failed:
        if not prev:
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
        field = {'alarm': ['alarm', 'map'], 'special': ['special'], 'embassy': ['embassy'], 'quarantine': ['diseases'], 'notice': ['notices']}
        idx = {c['iso']: c for c in countries}
        for iso, oc in old.items():
            if iso not in idx:
                idx[iso] = oc
                countries.append(oc)
        for name in failed:
            for iso, oc in old.items():
                for f in field[name]:
                    idx[iso][f] = oc.get(f)

    st = load('config/settings.json')
    for c in countries:
        c['mapImg'] = c['map'] if st.get('show_risk_map', True) and c.get('map') else ''
    data = {'sample': False, 'partial': [], 'updated': updated, 'contact': st.get('contact', {}), 'featured': st.get('featured', []),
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
