#!/usr/bin/env python3
"""Word 학회 양식(.docx)의 스타일·쪽 설정·예시 문단을 뽑아 spec.yaml 작성을 돕는다.

사용: python scripts/inspect_template.py journals/<j>/template.docx
"""
import sys
from collections import Counter

import docx
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn


def pt(v):
    return f"{v.pt:.1f}pt" if v is not None else "-"


def mm(v):
    return f"{v.mm:.1f}mm" if v is not None else "-"


def main(path):
    d = docx.Document(path)
    print(f"# 양식 분석: {path}\n")

    print("## 쪽 설정")
    for i, s in enumerate(d.sections):
        cols = s._sectPr.find(qn("w:cols"))
        ncol = cols.get(qn("w:num")) if cols is not None else None
        print(f"- 구역 {i + 1}: 용지 {mm(s.page_width)} x {mm(s.page_height)}, 여백 위 {mm(s.top_margin)} 아래 {mm(s.bottom_margin)} "
              f"왼 {mm(s.left_margin)} 오 {mm(s.right_margin)}, 단 {ncol or 1}")

    used = Counter()
    examples = {}
    for p in d.paragraphs:
        name = p.style.name if p.style is not None else ""
        if p.text.strip():
            used[name] += 1
            examples.setdefault(name, p.text.strip()[:80])
    for t in d.tables:
        for row in t.rows:
            for cell in row.cells:
                for p in cell.paragraphs:
                    if p.text.strip():
                        used[p.style.name] += 1
                        examples.setdefault(p.style.name, "[표 안] " + p.text.strip()[:70])

    print("\n## 문단 스타일 (양식에서 실제로 쓰인 것 우선)")
    print("| 스타일 | 사용 | 글꼴 | 크기 | 굵게 | 정렬 | 행간 | 예시 문단 |")
    print("|---|---|---|---|---|---|---|---|")
    styles = [s for s in d.styles if s.type == WD_STYLE_TYPE.PARAGRAPH]
    styles.sort(key=lambda s: -used.get(s.name, 0))
    for s in styles:
        if used.get(s.name, 0) == 0 and not s.name.lower().startswith(("heading", "caption", "title", "normal", "body")):
            continue
        f, pf = s.font, s.paragraph_format
        east = None
        rpr = s.element.rPr
        if rpr is not None and rpr.rFonts is not None:
            east = rpr.rFonts.get(qn("w:eastAsia"))
        font = f.name or "-"
        if east:
            font += f" / 한글 {east}"
        ls = pf.line_spacing
        ls = f"{ls:.2f}" if isinstance(ls, float) else (pt(ls) if ls is not None else "-")
        align = str(pf.alignment).split(".")[-1] if pf.alignment is not None else "-"
        ex = examples.get(s.name, "").replace("|", "/")
        print(f"| {s.name} | {used.get(s.name, 0)} | {font} | {pt(f.size)} | {f.bold} | {align} | {ls} | {ex} |")

    print("\n## 양식 안 안내 문구 후보 (규정이 적혀 있을 수 있음)")
    kw = ("이내", "words", "단어", "자 ", "글자", "pt", "포인트", "keyword", "키워드", "주제어", "abstract", "초록", "요약",
          "fig", "그림", "table", "표 ", "참고문헌", "reference", "쪽", "page", "작성", "기재", "must", "should")
    for p in d.paragraphs:
        t = p.text.strip()
        if t and any(k.lower() in t.lower() for k in kw) and len(t) < 400:
            print(f"- ({p.style.name}) {t}")


if __name__ == "__main__":
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    main(sys.argv[1])
