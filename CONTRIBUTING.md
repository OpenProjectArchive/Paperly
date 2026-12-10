# Paperly 개발·운영

## 로컬 확인

Python 3.12 이상과 Node.js를 사용합니다.

```sh
pip install -r requirements.txt
python -m unittest discover -s tests -v
node tests/test_library.cjs
python scripts/collect.py
python scripts/build.py
python -m http.server 8000 --directory dist
```

`site/library.js`는 출판 근거 검증과 연도·트랙·프리프린트 분리 로직입니다. `site/app.js`와 `site/styles.css`가 화면과 상호작용, `scripts/collect.py`가 수집과 보관, `scripts/build.py`가 정적 빌드를 담당합니다.

기존 논문 ID를 변경하지 않습니다. 누락된 저자·날짜·초록·트랙은 추정하지 않습니다. 버전을 연결할 때 제목 일치만으로 학회 수록 여부를 인정하지 않습니다. 데이터 구조와 근거 정책은 [데이터 모델](docs/DATA_MODEL.md)을 참고하세요.

## 수집 이력과 배포

이전 성공 배포의 `data/state.json.gz`를 복원해 새 자료를 합칩니다. 스냅샷을 복원할 수 없으면 이력을 버리는 새 배포를 중단합니다. 수집 결과는 `data/feed.json`에 보관하고 Git에서는 제외합니다. 출처 일부가 실패해도 이전 자료를 유지합니다.

워크플로는 하루 두 번, main 변경 시, 수동 실행 시 수집·검사·배포를 수행합니다. `PAPERLY_ARCHIVE_START=2020`, `PAPERLY_ARCHIVE_BATCH=64`가 기본값입니다. 이미 처리한 권은 건너뛰고 30일이 지나거나 수집기 버전이 바뀌면 다시 대조합니다. 실패한 권도 재시도하며 실행 시간 한도를 넘긴 경우 마지막 성공 배포를 유지합니다. Actions의 수동 실행에서 과거 권 작업 개수를 조절할 수 있습니다.

사이트는 연도별 검색 인덱스를 필요할 때 불러옵니다. 처음 방문할 때 과거 전체 논문이나 모든 초록을 내려받지 않습니다. 초록과 전체 저자는 상세 화면에서 요청합니다. 대용량 데이터 변경 커밋을 매일 생성하지 않습니다.

Pages Source는 GitHub Actions로 설정합니다. PR에서는 테스트·빌드만 실행하고 배포하지 않습니다. 공개 저장소의 예약 실행은 장기간 저장소 활동이 없으면 GitHub 정책에 따라 비활성화될 수 있으므로 실제 실행 상태를 확인하세요.

## 가독성 검사

일반 본문에 사용하는 핵심 색상 조합은 4.5:1 이상의 명암 대비를 테스트합니다. 이는 전체 WCAG 적합성 인증을 뜻하지 않습니다. 브라우저에서 키보드 포커스, 글자 확대, 좁은 화면의 줄바꿈과 전체 페이지 가로 넘침을 함께 확인합니다. 제목·본문의 행간과 읽기 폭을 유지하고 작은 연회색 글자로 정보를 숨기지 않습니다.

## Math rendering and language checks

KaTeX 0.19.1 is vendored under `site/vendor/katex/` with its MIT license and source integrity. The build copies its JavaScript, CSS and fonts to local assets, so math rendering does not require a CDN. `site/math.js` renders delimited math only, with trust disabled, bounded expansions and escaped fallback text. Original titles and abstracts remain unchanged in stored data and CSV exports. Screen-reader labels and search also receive readable math text.

Run `node tests/test_math.cjs` and `python scripts/check_build.py` after building. English interface audits exclude paper content but include language controls, labels, errors and accessibility text. The language link stays English in the English edition; Korean UI is under `/ko/`. Browser automatic translation is disabled for these deliberate language editions.

Math assets are restored by `python scripts/fetch_katex.py` before tests in CI, using the exact npm tarball and SHA-512 in `site/vendor/katex/VERSION`. Generated JavaScript/CSS/fonts are ignored by Git and self-hosted in the built site. `render.py` also prepares them when needed. Verified historical indexes from collector v7 remain valid until their normal 30-day refresh; newer current-year discovery runs independently.
