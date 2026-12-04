#!/usr/bin/env python3
"""pandoc --reference-doc 결과의 기본 스타일 이름을 학회 양식 스타일로 바꾼다.

spec.yaml 의 style_map: {pandoc 스타일 이름: 양식 스타일 이름}
사용: python scripts/apply_styles.py --in output/<j>/_pandoc.docx --spec journals/<j>/spec.yaml --out output/<j>/paper.docx
     [--template journals/<j>/template.docx]  # 결과에 양식 스타일이 없으면 양식의 styles.xml 을 복사해 넣음
"""
import argparse
import shutil
import sys
import tempfile
import zipfile
from collections import Counter
from pathlib import Path

import docx
import yaml
from docx.oxml.ns import qn


def copy_styles_part(src_docx: Path, template: Path, out: Path):
    """template 의 styles.xml 로 src 의 styles.xml 을 교체 (pandoc 이 일부 스타일을 안 가져온 경우)."""
    with zipfile.ZipFile(template) as zt:
        tmpl_styles = zt.read("word/styles.xml")
    with tempfile.NamedTemporaryFile(delete=False, suffix=".docx") as tf:
        tmp = Path(tf.name)
    with zipfile.ZipFile(src_docx) as zs, zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as zo:
        for item in zs.infolist():
            data = zs.read(item.filename)
            zo.writestr(item, tmpl_styles if item.filename == "word/styles.xml" else data)
    shutil.move(tmp, out)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="inp", required=True)
    ap.add_argument("--spec", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--template")
    a = ap.parse_args()

    spec = yaml.safe_load(Path(a.spec).read_text(encoding="utf-8"))
    smap = spec.get("style_map") or {}
    if not smap:
        sys.exit("spec.yaml 에 style_map 이 없습니다.")
    template = Path(a.template or (spec.get("format") or {}).get("template", ""))

    src = Path(a.inp)
    d = docx.Document(str(src))
    names = {s.name for s in d.styles}
    missing = sorted({v for v in smap.values() if v not in names})
    if missing and template.exists():
        print(f"결과 문서에 없는 양식 스타일 {missing} → 양식의 styles.xml 복사")
        tmp = Path(a.out).with_suffix(".styles_tmp.docx")
        copy_styles_part(src, template, tmp)
        d = docx.Document(str(tmp))
        tmp.unlink()
        names = {s.name for s in d.styles}
        missing = sorted({v for v in smap.values() if v not in names})
    if missing:
        print(f"경고: 양식에 없는 스타일 이름 {missing} — spec.yaml style_map 확인", file=sys.stderr)

    changed = Counter()
    body = d.element.body
    from docx.text.paragraph import Paragraph
    for p_el in body.iter(qn("w:p")):
        p = Paragraph(p_el, d)
        try:
            cur = p.style.name
        except Exception:
            continue
        tgt = smap.get(cur)
        if tgt and tgt in names and tgt != cur:
            p.style = d.styles[tgt]
            changed[f"{cur} → {tgt}"] += 1

    # 쪽 설정(용지·여백·단)을 양식의 첫 구역 설정으로 맞춤
    if template.exists():
        t = docx.Document(str(template))
        ts = t.sections[0]
        for s in d.sections:
            s.page_width, s.page_height = ts.page_width, ts.page_height
            s.top_margin, s.bottom_margin = ts.top_margin, ts.bottom_margin
            s.left_margin, s.right_margin = ts.left_margin, ts.right_margin
            tcols = ts._sectPr.find(qn("w:cols"))
            if tcols is not None:
                import copy
                old = s._sectPr.find(qn("w:cols"))
                new = copy.deepcopy(tcols)
                if old is not None:
                    old.addprevious(new)
                    s._sectPr.remove(old)
                else:  # 스키마 순서: cols 는 formProt/vAlign/.../docGrid 앞
                    after = ("formProt", "vAlign", "noEndnote", "titlePg", "textDirection", "bidi",
                             "rtlGutter", "docGrid", "printerSettings")
                    nxt = next((c for c in s._sectPr if any(c.tag == qn(f"w:{n}") for n in after)), None)
                    if nxt is not None:
                        nxt.addprevious(new)
                    else:
                        s._sectPr.append(new)

    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    d.save(a.out)
    print(f"저장: {a.out}")
    for k, v in changed.most_common():
        print(f"  {k}: {v}개 문단")


if __name__ == "__main__":
    main()
