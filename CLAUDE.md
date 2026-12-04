# Paper Formatter — 프로젝트 규칙

이 프로젝트는 하나의 논문 원고를 여러 학회지 양식으로 변환하고 검증한다.
실행 진입점은 `/journal-format <학회지폴더명>` 스킬이다.

## 폴더
- `manuscript/` : 원본 원고 (paper.docx / paper.tex / paper.md 중 하나 + 그림 파일). **절대 수정하지 않는다.**
- `journals/<journal>/` : 학회 양식(template.docx 또는 LaTeX 양식 파일들), 투고 규정(guidelines.pdf/.txt/.md), spec.yaml
- `output/<journal>/` : 변환 결과, changes.md, verify_report.md, 기타 산출물
- `scripts/` : 검사·변환 보조 스크립트 (아래)

## 절대 규칙
1. `manuscript/` 의 파일은 읽기만 한다. 모든 결과는 `output/<journal>/` 에 쓴다.
2. 양식 변환은 **형식만** 바꾼다. 수치, 수식, 결과, 주장, 인용 대상, 그림·표 내용은 바꾸지 않는다.
3. 분량(초록 길이, 쪽수 등)을 맞추려면 내용을 줄여야 하는 경우, 직접 줄이지 말고
   `output/<journal>/proposals.md` 에 축약안을 "제안"으로만 남긴다. 사용자가 승인하면 그때 반영한다.
4. 규정 해석에 근거가 없으면 추측하지 말고 `unspecified` 로 두고 사용자에게 묻는다.
5. 모든 수정·판정에는 spec.yaml 규칙 id(예: ABS-01)를 근거로 단다.
6. 학회 양식 파일(`journals/<journal>/` 의 원본 양식)은 수정하지 않는다. 필요하면 output 으로 복사해서 쓴다.

## 보조 스크립트
- `python scripts/check_spec.py --spec <spec.yaml> --doc <결과문서> [--pdf <pdf>] --out <prefix>`
  : spec.yaml 의 기계 검사 항목(check 필드) 자동 검사. 결과 <prefix>.md / <prefix>.json, FAIL 있으면 exit 1
- `python scripts/diff_content.py --orig <원본> --new <결과문서> --spec <spec.yaml> --out <prefix>`
  : 원본 대비 수치·수식·그림·표·인용·문장 보존 여부 검사
- `python scripts/inspect_template.py <template.docx>`
  : Word 양식의 스타일 목록, 여백·용지·단 설정, 안내 문구 추출 (spec 작성용)
- `python scripts/apply_styles.py --in <pandoc결과.docx> --spec <spec.yaml> --out <최종.docx>`
  : pandoc 기본 스타일 이름을 spec.yaml 의 style_map 에 따라 학회 양식 스타일로 바꿈

## 변환 도구
- docx → docx : `pandoc <원본> -o tmp.docx --reference-doc=<template.docx>` 후 `apply_styles.py`
- docx/md → LaTeX : `pandoc <원본> -t latex` 로 본문을 만든 뒤 학회 예제 .tex 의 본문 자리에 넣는다
- LaTeX 결과는 `latexmk -pdf` 로 반드시 컴파일 확인. 컴파일 실패는 FAIL 이다.
- docx 결과의 쪽수 확인: `soffice --headless --convert-to pdf --outdir <dir> <docx>`
- 필요 패키지: `pip install python-docx pyyaml pypdf` / pandoc / (LaTeX 양식이면) TeX Live / (쪽수 확인) LibreOffice
