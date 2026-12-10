# 국외출장 안전·건강 안내 페이지

외교부·질병관리청 공공데이터로 국외출장자용 안내 페이지를 매일 자동 갱신합니다.

## 자동 갱신

- 매일 오전 7시 40분(한국 시간)에 자동 실행되어 8시 전 반영을 목표로 합니다.
- GitHub 예약 실행은 몇 분~수십 분 늦게 시작될 수 있습니다.
- 바로 갱신하려면: Actions 탭 → 「국외출장 안내 페이지 자동 갱신」 → Run workflow

## 처음 설정 (1회)

1. github.com 가입
2. New repository → 이름 입력(예: trip-safety) → **Public** → Create repository
3. 「uploading an existing file」 → 압축을 푼 파일·폴더를 모두 끌어다 놓기 → Commit changes
   - `.github` 폴더가 안 올라가면: Add file → Create new file → 이름에 `.github/workflows/update.yml` 입력 → 파일 내용 붙여넣기
4. Settings → Secrets and variables → Actions → New repository secret
   - Name: `DATA_GO_KR_KEY` / Secret: 공공데이터포털 인증키
5. Settings → Actions → General → Workflow permissions → **Read and write permissions** → Save
6. Settings → Pages → Source: **GitHub Actions**
7. Actions 탭 → 「국외출장 안내 페이지 자동 갱신」 → Run workflow → 초록색 체크 확인
8. Settings → Pages 상단의 주소가 출장자에게 보낼 링크입니다

## 내용 고치기 (GitHub 웹에서 파일 → 연필 아이콘 → Commit)

| 파일 | 고치는 내용 |
|---|---|
| `config/settings.json` | 기관 연락처(`tel`), 첫 화면 국가 버튼(`featured`) |
| `config/diseases.json` | 감염병별 잠복기·증상·예방 문구 |
| `config/embassy_overrides.json` | 잘못된 공관 정보 숨기기·고치기 |
| `template.html` | 화면 문구, 행동요령, 출국 전 점검 항목 |

고친 뒤 Run workflow를 누르면 바로 반영됩니다.

## 문제가 생겼을 때

- 실행이 빨간 X로 끝나면 해당 실행을 눌러 로그 화면을 캡처해 Claude에게 보내세요.
- API 일부가 실패해도 페이지는 직전 데이터로 유지됩니다.
- 인증키 활용기간이 끝나면 공공데이터포털에서 연장하세요(키가 바뀌면 4번 다시).
