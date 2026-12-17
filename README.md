# 미·일 지수 & 기준금리 비교 개인용 PWA

GitHub 무료 계정만으로 **하루 1회 자동 데이터 갱신(GitHub Actions)** + **폰·PC 공용 웹앱(PWA)**을 운영하는 패키지입니다.

## 포함된 파일
- `tickers.json` : 비교할 미국·일본 종목코드와 기본 표시 이름 목록
- `catalog.json` : 한국어·영어·일본어·코드로 바로 검색되는 자동완성 종목 사전 (원하는 항목 추가 가능)
- `fetch_data.py` : 종목별 안전 조회(오타·실패 티커가 있어도 전체 업데이트가 멈추지 않고 `failed_tickers`에 기록)
- `.github/workflows/update_data.yml` : 평일 한국·일본 시간 오전 07:30에 자동 실행
- `index.html`, `manifest.json`, `sw.js` :
  - **왼쪽 축:** 지수/ETF 고점 대비 정규화 (`고점 대비 낙폭(%)` / `고점=100`)
  - **오른쪽 축:** 미국 연준·일본은행 기준금리 (계단형)
  - 일봉·주봉·월봉 즉시 전환
  - **체크리스트:** 체크박스 선택/해제, `✎` 이름 편집, **종목 자동완성 검색 추가**, `조회 실패` 빨간 배지 표시, `tickers.json` 복사/다운로드

## 설치 순서 (처음 한 번만)
1. **GitHub 무료 계정** 생성 후 **Private(비공개) 저장소** 생성.
2. 압축을 푼 모든 파일을 저장소에 업로드(`.github/workflows/update_data.yml` 숨김 폴더 포함).
3. 저장소 **Settings → Actions → General → Workflow permissions**에서 **Read and write permissions** 선택 후 저장.
4. 상단 **Actions → Update Market Data → Run workflow**로 첫 데이터 수집 실행.
5. **Cloudflare Pages**(무료)에 비공개 저장소를 연결(Build command 비움, Output directory `/`)해 발급된 주소를 폰 홈 화면에 추가.

## 새 종목 찾는 법
- 체크리스트 위 **검색창**에 코드(`1306`, `2558`, `QQQ`)나 이름(`토픽스`, `올컨트리`, `도요타`, `トヨタ`, `반도체`)만 입력하면 후보가 바로 뜹니다.
- 후보를 클릭하면 시장·티커·이름이 자동 입력되니 **`+ 종목 추가`**만 누르고, **`tickers.json 복사`**로 GitHub 저장소에 반영한 뒤 Actions를 실행하시면 됩니다.
- 혹시 오타가 나도 전체 수집은 정상 완료되고, 해당 종목만 체크리스트에 빨간 **`조회 실패`** 배지로 표시됩니다.
