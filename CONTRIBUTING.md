# Paperly 개발·운영

## 로컬 실행

Python 3.12 이상과 Node.js를 사용합니다.

```sh
pip install -r requirements.txt
python -m unittest discover -s tests -v
python scripts/collect.py
python scripts/build.py
python -m http.server 8000 --directory dist
```

`site/`는 화면, `scripts/collect.py`는 수집기, `scripts/build.py`는 정적 빌드입니다. 원본 메타데이터는 `data/feed.json`에 저장하며 Git에서는 제외합니다. 빌드에는 작은 초기 목록과 전체 검색용 인덱스, 요청 시 로드하는 초록 묶음이 포함됩니다.

## 자동 갱신과 배포

`.github/workflows/update-and-deploy.yml`이 하루 두 번, `main` 변경 시, 수동 실행 시 수집·테스트·배포를 수행합니다. PR에서는 배포하지 않습니다. Pages Source는 **GitHub Actions**로 설정합니다.

이전 성공 배포의 공개 `data/state.json.gz`가 수집 이력 스냅샷입니다. 다음 실행이 이를 복원해 갱신합니다. 개별 출처가 실패해도 이전 자료와 마지막 성공 시각을 유지합니다. 데이터가 전혀 없으면 빈 사이트 배포를 중단합니다. arXiv만 있는 항목은 120일을 보관하며 학회 논문은 유지합니다. Git 저장소에 대용량 데이터 변경 커밋을 반복 생성하지 않습니다.

공개 저장소의 예약 워크플로는 GitHub 정책에 따라 장기간 저장소 활동이 없으면 비활성화될 수 있습니다. Actions에서 실행 상태를 주기적으로 확인하세요.

## 출처와 범위

- arXiv: 공식 RSS `cs.AI`, `cs.CL`, `cs.CV`, `cs.LG`, `cs.RO`, `q-bio.NC`. 채널 날짜는 공개 알림일입니다.
- NeurIPS·ICLR: 공식 Proceedings의 최신 연도 전체 제목 목록. 초록은 실행마다 최대 35편씩 보강합니다.
- ICML: PMLR 최신 ICML 권의 제목·저자·링크 목록.
- CVPR·ICCV: CVF 최신 본 학회 목록. 워크숍과 Findings 제외.
- ECCV: ECVA에서 공개된 최신 연도 목록.
- ACL·EMNLP·NAACL: 공식 Anthology XML의 최근 2년 중 최신 공개 연도.
- AAAI: 공식 OJS 공개 RSS가 제공하는 최근 항목.

출처의 공개 범위를 표시하고 수집 성공을 전수 수집과 동일시하지 않습니다. 접근 제한을 우회하지 않으며 오류를 숨기지 않습니다. AI 요약과 채택 상태 추론은 하지 않습니다.
