# Paper Formatter — 학회지 양식 변환·검증 Claude Code 에이전트

논문 원고 하나를 여러 학회지 양식(Word / LaTeX)으로 변환하고, 규정 준수와 내용 보존을 독립적으로 검증합니다.

```
/journal-format <학회지폴더>
   ├─ template-analyzer : 양식 + 투고 규정 → spec.yaml        (spec.yaml 이 없을 때만, 결과를 사용자에게 확인받음)
   ├─ formatter         : 원고 → output/<학회지>/paper.docx|tex
   └─ verifier          : 규정 검사 + 내용 보존 검사 → verify_report.md   (쓰기 권한 없음)
        └─ FAIL 이면 formatter ↔ verifier 최대 3회 반복
```

## 1. 설치
```bash
pip install -r requirements.txt          # python-docx, pyyaml, pypdf
# pandoc (필수), LibreOffice (docx 쪽수 확인용, 선택), TeX Live (LaTeX 양식이면 필수)
#   Windows: winget install JohnMacFarlane.Pandoc / TheDocumentFoundation.LibreOffice / MiKTeX 또는 TeX Live
#   macOS  : brew install pandoc && brew install --cask libreoffice mactex
```
이 폴더를 그대로 작업 폴더로 쓰고, 이 폴더에서 `claude` 를 실행합니다.
(`.claude/agents`, `.claude/skills`, `CLAUDE.md` 가 자동으로 로드됩니다.)

## 2. 파일 넣기
```
manuscript/paper.docx            # 원고 (또는 paper.tex + 그림, paper.md). HWP 는 DOCX 로 저장해서
journals/sample/template.docx      # 학회 양식 (LaTeX 면 .cls/.bst/예제 .tex 를 폴더째)
journals/sample/guidelines.pdf     # 투고 규정 (웹페이지면 PDF 로 저장하거나 URL 을 guidelines.txt 에)
```
학회지마다 `journals/` 아래에 폴더를 하나씩 만듭니다. `journals/_example/spec.yaml` 은 형식 예시입니다.

## 3. 실행
```
> /journal-format sample
```
1. 처음이면 spec.yaml 을 만들고 요약을 보여줍니다 → 숫자 규칙(분량·초록 길이)과 `unspecified` 항목만 확인하면 됩니다.
2. 변환 → 검증 → 수정을 반복합니다.
3. 결과: `output/sample/` 에 `paper.docx`(또는 `.tex`+`.pdf`), `changes.md`, `proposals.md`, `verify_report.md`

`proposals.md` 에는 초록 축약안, 섹션 구조 변경, 누락된 서지 정보처럼 **내용을 바꿔야 하는 항목**이 들어갑니다.
에이전트는 이런 변경을 스스로 하지 않고 승인을 기다립니다.

## 4. 검사 스크립트 단독 사용
```bash
python scripts/inspect_template.py journals/sample/template.docx
python scripts/check_spec.py  --spec journals/sample/spec.yaml --doc output/sample/paper.docx --out output/sample/_auto_check
python scripts/diff_content.py --orig manuscript/paper.docx --new output/sample/paper.docx --spec journals/sample/spec.yaml --out output/sample/_content_diff
python scripts/apply_styles.py --in output/sample/_pandoc.docx --spec journals/sample/spec.yaml --out output/sample/paper.docx
```
| 스크립트 | 하는 일 |
|---|---|
| check_spec.py | spec.yaml 의 `check` 규칙 자동 검사 (초록 단어·자수, 키워드 수, 섹션 순서, 캡션 형식·번호, 인용↔참고문헌, 쪽수, 필수 문구, 양식 스타일 사용) |
| diff_content.py | 원본 대비 수치·수식·그림·표·캡션·인용·참고문헌 개수·초록·본문 문장 보존 확인 |
| inspect_template.py | Word 양식의 스타일(글꼴·크기·행간), 여백·단, 안내 문구 추출 |
| apply_styles.py | pandoc 결과의 기본 스타일을 양식 스타일로 바꾸고 쪽 설정을 양식과 맞춤 |

## 5. 알아둘 한계
- **자동 검사는 1차 필터**입니다. 참고문헌 세부 형식(구두점·이탤릭), 캡션 위치, 폰트 등은 verifier 가 직접 확인하고,
  최종 제출 전에는 PDF 로 한 번 눈으로 보세요.
- docx 의 쪽수는 LibreOffice 로 계산해 Word 와 1쪽 정도 다를 수 있습니다.
- 수식 안의 숫자는 수치 비교에서 빠지고, 수식은 개수로만 비교합니다.
- docx ↔ LaTeX 처럼 형식이 바뀌면 인용 방식이 달라 인용 비교는 WARN 으로 표시되고 changes.md 의 대응표로 확인합니다.
- HWP 는 직접 다루지 않습니다. 한글에서 DOCX 로 저장해 넣고, 제출본만 한글에서 다시 HWP 로 저장하세요.

## 6. 폴더 구조
```
paper-formatter/
├── CLAUDE.md
├── README.md
├── requirements.txt
├── .claude/
│   ├── agents/  template-analyzer.md  formatter.md  verifier.md
│   └── skills/journal-format/SKILL.md
├── scripts/     docio.py  check_spec.py  diff_content.py  inspect_template.py  apply_styles.py
├── journals/_example/spec.yaml
├── manuscript/
└── output/
```
