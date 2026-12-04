---
name: journal-format
description: manuscript/ 의 논문을 journals/<journal>/ 의 학회지 양식으로 변환하고 독립 검증까지 반복한다. 사용법 /journal-format <journal 폴더명>
---
# 학회지 양식 변환·검증

대상 학회지: `journals/$ARGUMENTS/`
인자가 비었으면 `journals/` 아래 폴더 목록(_example 제외)을 보여주고 어느 것인지 묻는다.

## 0. 준비 확인
- `manuscript/` 에 원고(paper.docx | paper.tex | paper.md)가 하나 있는지 확인. 여러 개면 어느 것인지 묻는다.
- `journals/$ARGUMENTS/` 에 양식 파일과 투고 규정이 있는지 확인. 투고 규정이 없으면
  "양식 파일만으로는 분량·초록 길이 같은 규칙을 알 수 없다"고 알리고, 계속할지 묻는다.
- `output/$ARGUMENTS/` 폴더를 만든다.

## 1. 규정 분석
- `journals/$ARGUMENTS/spec.yaml` 이 없으면 **template-analyzer** 서브에이전트에게 맡긴다.
- 결과 요약(숫자 규칙, unspecified 목록)을 사용자에게 보여주고 **확인을 받은 뒤** 다음 단계로 간다.
  사용자가 고쳐 달라고 하면 spec.yaml 을 고친다.
- spec.yaml 이 이미 있으면 이 단계를 건너뛴다.

## 2. 변환
**formatter** 서브에이전트에게 맡긴다. 전달: 학회지 폴더명, 원고 경로.

## 3. 검증
**verifier** 서브에이전트에게 맡긴다. 전달: 학회지 폴더명, 원고 경로, 결과 문서 경로.
반환된 리포트를 `output/$ARGUMENTS/verify_report.md` 로 저장한다 (회차마다 `verify_report_r<n>.md` 도 남긴다).

## 4. 수정 반복
- RESULT: FAIL 이면 verify_report.md 를 formatter 에게 넘겨 FAIL 항목만 고치게 하고, 다시 verifier 를 부른다.
- 최대 3회. 같은 FAIL 이 2회 연속 남으면 반복을 멈춘다.

## 5. 마무리 보고 (사용자에게)
- 최종 결과 파일 경로와 RESULT
- 남은 FAIL / WARN 목록 (한 줄씩)
- `proposals.md` 의 항목 (축약안, 구조 변경, 누락 서지 정보) — 승인하면 반영하겠다고 묻는다
- spec.yaml 의 unspecified 항목 중 학회에 문의가 필요한 것
