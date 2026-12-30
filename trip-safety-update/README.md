# 국외출장 안전·건강 안내 페이지

외교부·질병관리청 공공데이터로 국외출장자용 안내 페이지를 매일 자동 갱신합니다.

## 자동 갱신

- 매일 오전 5시 47분과 6시 37분(한국 시간)에 두 번 실행되어 8시 전 반영을 목표로 합니다.
- GitHub 예약 실행은 30분~1시간 넘게 늦게 시작되기도 합니다.
- 바로 갱신하려면: Actions 탭 → 「국외출장 안내 페이지 자동 갱신」 → Run workflow
- 여행경보 자료가 이틀 넘게 오래되면 페이지 위쪽에 안내 띠가 저절로 나옵니다.

## 안내 문자 보내기

- 주소 끝에 `#msg`를 붙이거나, 첫 화면 맨 아래 「담당자용 · 안내 문자 만들기」를 누릅니다.
- 출장 국가를 고르면 출국 전·귀국 후 문안과 링크가 만들어지고, 단추를 눌러 복사합니다.
- 링크에는 나라와 귀국일만 들어갑니다. 이름·연락처는 들어가지 않습니다.

| 주소 끝 | 열리는 화면 |
|---|---|
| `#vn` | 베트남 국가정보 (출국 전 문자용) |
| `#vn-20270115` | 귀국일 2027.1.15.이 채워진 베트남 귀국 후 화면 (귀국 후 문자용) |
| `#vn-sos` | 베트남 긴급 화면 |

## 분기마다 할 일 (3월·6월·9월·12월 말)

- `config/quarantine.json`: 중점검역관리지역(Q-CODE 의무 국가)과 중국·미국의 검역 감염병을 질병관리청 안내문대로 고칩니다.
- 공공데이터에는 이 내용이 없어 손으로 고쳐야 합니다. 안내문 PDF를 Claude에게 보내면 파일로 만들어 줍니다.
- 고치지 않으면 기간이 끝난 뒤 페이지에 "지정 목록이 바뀌었을 수 있다"는 문구가 붙습니다.

## 처음 설정 (1회)

1. github.com 가입
2. New repository → 이름 입력(예: trip-safety) → **Public** → Create repository
3. 「uploading an existing file」 → 압축을 푼 파일·폴더를 모두 끌어다 놓기 → Commit changes
   - `.github` 폴더가 안 올라가면: Add file → Create new file → 이름에 `.github/workflows/update.yml` 입력 → 파일 내용 붙여넣기
4. Settings → Secrets and variables → Actions → New repository secret
   - Name: `DATA_GO_KR_KEY` / Secret: 공공데이터포털 인증키
   - 활용신청할 API 6종: 외교부 국가·지역별 여행경보, 특별여행주의보, 재외공관 정보, 여행경보 조정, 현지연락처, 질병관리청 검역관리지역
5. Settings → Actions → General → Workflow permissions → **Read and write permissions** → Save
6. Settings → Pages → Source: **GitHub Actions**
7. Actions 탭 → 「국외출장 안내 페이지 자동 갱신」 → Run workflow → 초록색 체크 확인
8. Settings → Pages 상단의 주소가 출장자에게 보낼 링크입니다

저장소 이름을 바꾸면 링크 주소도 바뀌고, 이전 링크는 새 링크로 넘어가지 않습니다.

## 내용 고치기 (GitHub 웹에서 파일 → 연필 아이콘 → Commit)

| 파일 | 고치는 내용 |
|---|---|
| `config/settings.json` | 기관 연락처(`tel`), 첫 화면 국가 버튼(`featured`) |
| `config/quarantine.json` | Q-CODE 의무 국가, 중국·미국 검역 감염병(분기마다) |
| `config/diseases.json` | 감염병별 잠복기·증상·예방 문구 |
| `config/embassy_overrides.json` | 틀린 공관 연락처 고치기·숨기기, 빠진 공관 넣기 |
| `config/local_numbers.json` | 현지 경찰·구급·화재 번호와 안내 문구 |
| `template.html` | 화면 문구, 행동요령, 출국 전 점검 항목, 도시 검색어 |

고친 뒤 Run workflow를 누르면 바로 반영됩니다.

## 문제가 생겼을 때

- 실행이 빨간 X로 끝나면 해당 실행을 눌러 로그 화면을 캡처해 Claude에게 보내세요. 페이지는 이전 상태로 유지됩니다.
- API 일부만 실패하면 그 항목만 직전 자료를 쓰고, 화면 아래에 항목별 기준일이 따로 나옵니다.
- 실행 화면의 노란 주의(warning)에는 바뀐 공관 번호, 사라진 현지 신고 번호, 끝나 가는 검역 목록이 적힙니다.
- 공관 긴급번호는 외교부 두 자료(재외공관 정보, 현지연락처)를 날마다 대조합니다. 서로 다르면 현지연락처를 따르고, 그 자료에 콜센터만 적힌 공관은 영사안전콜센터로 안내합니다.
- 인증키 활용기간이 끝나면 공공데이터포털에서 연장하세요(키가 바뀌면 4번 다시).
