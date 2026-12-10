# 출판 기록과 수집 범위

## 논문과 출판 기록

`paper.id`는 읽음·저장 상태에서 사용하는 영구 키입니다. 기존 ID를 재생성하지 않습니다. 하나의 논문에는 여러 `publications`가 있을 수 있습니다.

```json
{
  "venue": "ICLR",
  "year": 2020,
  "track": "Main",
  "url": "https://공식-출판-기록",
  "collection_url": "https://공식-목록",
  "evidence": "official-proceedings"
}
```

위 주소는 필드 구조를 설명하는 자리표시자이며 실제 데이터가 아닙니다. 각 기록에는 실제 공식 링크를 저장합니다. `official-proceedings`는 공식 출판/프로그램 목록, `publisher-metadata`는 출판사가 등록한 서지 메타데이터입니다. arXiv의 학회 언급이나 키워드 일치만으로 이 기록을 만들지 않습니다. 본 학회·워크숍·Findings 등의 구분도 원본 목록에 근거하며, 알 수 없으면 `Unspecified`로 둡니다.

arXiv ID·DOI·동일 출처 URL로 먼저 논문을 연결합니다. 제목 기반 후보는 저자 일치가 있을 때만 연결하고, 저자가 없거나 다른 경우에는 별도 논문으로 남깁니다. 원본의 누락된 날짜·저자·초록은 추정해서 채우지 않습니다.

## 수집 목록

`collections`는 출처×연도의 작업 목록입니다. `listed_count`는 수집기가 읽은 원본 목록의 항목 수, `captured_count`는 저장한 출판 URL 수입니다. 양쪽이 같아도 학회 전체·모든 트랙을 독립 검증했다는 뜻은 아닙니다.

- `pending`: 수집 대기
- `indexed`: 해당 출처 목록 대조
- `partial`: 부분 수집 또는 대조 필요
- `unavailable`: 자동 수집기가 해당 연도의 공개 목록을 찾지 못함
- `error`: 수집 오류, 재시도 필요

실패해도 기존 논문과 마지막 성공 시각을 유지합니다. 2020년부터 최근 연도까지 과거 권을 차례로 채웁니다. 이미 처리한 권은 건너뛰고 30일이 지나면 다시 대조합니다. 원본 스냅샷을 복원할 수 없는 경우에는 기존 이력을 지우는 새 배포를 중단합니다.

## 범위 제한

기본 화면은 본 학회 트랙만 표시합니다. 모든 트랙을 선택하면 확인된 부속 트랙과 트랙 미확인 기록도 볼 수 있습니다. AAAI는 Proceedings ISSN `2374-3468`로 출판사 등록 Crossref 메타데이터를 조회하며, 트랙 미확인 기록을 임의로 본 학회로 바꾸지 않습니다.

CVF 수집기는 CVPR·ICCV 본 학회만, NeurIPS 수집기는 주 Proceedings를 대상으로 합니다. 독립적으로 출판된 워크숍이나 NeurIPS 2021의 별도 Datasets and Benchmarks 권은 현재 이 목록에 포함되지 않습니다. arXiv는 지정한 RSS 주제만 수집하며 전체 arXiv가 아닙니다.

## Topics and language editions

Topics are recomputed for the entire retained archive from titles and available abstracts. AI4Science (molecular, protein, physical, climate and related scientific applications) and NeuroAI (brain, neuroscience, neural decoding and related work) are independent, multi-label categories. VLM matches vision-language terms rather than all image/video research. Audio covers speech and audio terms. Keyword labels are navigational hints, not expert classification or quality scores. arXiv RSS includes cs.SD and eess.AS for speech/audio discovery.

The root page is English and `/ko/` is Korean. Both use shared year shards, stable paper IDs and browser storage. UI translations are explicit in `site/en.json`, compiled at build time with an untranslated-interface check; paper titles and abstracts are not translated. Publication record URLs point to individual source records, including official proceedings, anthology, program and publisher pages. We do not synthesize virtual poster URLs.

## Official program discovery (local revision)

NeurIPS editions are checked against both the proceedings site and the conference virtual program. A proceedings index that ends at an older year is not evidence that the current conference has no official list. The collector discovers program/abstract JSON links from the official program HTML and verifies its year. It rejects incomplete event responses, deduplicates repeated oral/poster/location events using the official review identifier and track, and maps tracks only from explicit source groups. Unknown groups stay unspecified.

`official-program` evidence confirms an accepted conference-program entry and is kept distinct from `official-proceedings` and publisher metadata. Main, Evaluations & Datasets, Position and other tracks are not mixed. The 2026 snapshot provides 9,274 events, from which 9,003 accepted records across three explicitly identified tracks were verified (7,896 Main). This is not a completeness claim for other tracks. A shared review identifier may have records in more than one track.

The collection stores the index URL, data URL, event count, deduplicated record count and source track. Counts are scoped to the active source index. Program evidence is preserved when proceedings later become available. Unverified current-year collections retry daily rather than waiting a month; the UI says source checking is needed instead of asserting no official list exists.

Optional previews come from actual poster image URLs listed in the official program and are labeled as posters, not claimed to be extracted key figures. No replacement image is invented for papers without a preview. Excerpts are original abstract text, not generated summaries.

## Edition audit and community signals

ECCV 2026 now uses both its organizer accepted-paper HTML and the program JSON linked from its official virtual page. The accepted poster URLs must agree exactly (2,834 entries in the audited snapshot). ECVA proceedings lag does not imply no accepted-paper list. Ten previously unavailable cells are instead source-cited `not_scheduled` records in `data/edition-audit.json`: no edition listed in the organizer histories, distinct from collection failure.

`signals.py` reads the public Hugging Face daily-papers API with `sort=trending&limit=100`. Source rank, votes and observation time are retained, including actual prior-snapshot rank changes when available. Popularity never establishes conference evidence. Existing records link by arXiv identity or normalized title plus authorship; title alone is insufficient. Failed signal collection preserves the preceding successful snapshot. The current schedule remains twice daily; these are timestamped snapshots, not live global trend measurements.

Personal research profiles contain up to 20 explicit phrases and 20 excluded phrases, saved only in browser storage. No default research field is silently assigned. Explainable lexical matching uses titles, abstract excerpts and topic labels, with word-order variation and a small explicit alias set; it is not semantic embedding retrieval or a calibrated probability. A popular unrelated paper cannot pass the personal relevance filter. The overlap view is limited to the collected HF signal sample and can legitimately be empty.

Motion includes response transitions and actual provider-supplied video demos. Videos load/play only while visible, muted, and when motion is enabled; inactive tabs pause them. User motion preferences and reduced-motion settings are respected. No fabricated trend movement is displayed.
