#!/usr/bin/env python3
"""원본 원고와 변환 결과를 비교해 '내용'이 보존됐는지 검사한다 (형식 차이는 무시).

비교 항목: 수치(소수 또는 2자리 이상 숫자), 수식 개수, 그림(이미지) 개수, 표 개수,
          그림/표 캡션 개수, 인용 번호·키 집합, 참고문헌 개수, 초록 문장, 본문 문장
사용: python scripts/diff_content.py --orig manuscript/paper.docx --new output/<j>/paper.docx --out output/<j>/_content_diff
FAIL 이 있으면 exit 1
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docio  # noqa: E402

REF_LABEL = re.compile(r"(figs?\.?|figures?|그림|tables?|표|eqs?\.?|equations?|식|section|sec\.|절|장)\s*\(?\d+(\.\d+)*\)?", re.I)


def numbers(blocks) -> Counter:
    c = Counter()
    for b in blocks:
        if b["type"] == "heading":
            continue
        t = docio.NUM_CITE_RE.sub(" ", b["text"])
        t = REF_LABEL.sub(" ", t)
        if b["type"] == "caption":
            t = re.sub(r"^\s*(fig\.?|figure|그림|table|표)\s*\d+[.:]?", " ", t, flags=re.I)
        for m in re.finditer(r"(?<![\w.])\d{1,3}(?:,\d{3})+(?:\.\d+)?|(?<![\w.])\d+(?:\.\d+)?", t):
            v = m.group(0).replace(",", "")
            if "." in v or len(v) >= 2:
                c[v.rstrip("0").rstrip(".") if "." in v else v] += 1
    return c


REF_WORDS = re.compile(r"(figs?\.?|figures?|tables?|eqs?\.?|equations?|그림|표|식)\s*\(?\d*(\.\d+)?\)?", re.I)


def strip_refs(t: str) -> str:
    """인용 번호·그림/표/식 참조는 형식마다 표기가 달라 비교에서 뺀다."""
    t = docio.NUM_CITE_RE.sub(" ", t)
    return REF_WORDS.sub(" ", t)


def norm_sent(s: str) -> str:
    return re.sub(r"[^0-9a-z가-힣]", "", s.lower())


def sentences(blocks) -> list[str]:
    out = []
    for b in blocks:
        if b["type"] != "para" or b.get("in_table"):
            continue
        for s in re.split(r"(?<=[.!?。])\s+|(?<=다\.)\s*", strip_refs(b["text"])):
            s = s.strip()
            if len(norm_sent(s)) >= 25:
                out.append(s)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--orig", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--out", required=True)
    ap.add_argument("--spec", help="결과 문서의 제목 스타일 인식용 (style_map)")
    args = ap.parse_args()

    spec = None
    if args.spec:
        import yaml
        spec = yaml.safe_load(Path(args.spec).read_text(encoding="utf-8"))
    o, n = docio.load(args.orig), docio.load(args.new, spec)
    of, ob, orf = docio.split_sections(o)
    nf, nb, nrf = docio.split_sections(n)
    rows = []

    def add(item, status, detail):
        rows.append(dict(item=item, status=status, detail=detail))

    # 개수 비교
    for name, a, b in [("수식 개수", o.equations, n.equations),
                       ("이미지(그림) 개수", o.images, n.images),
                       ("표 개수", o.tables, n.tables),
                       ("그림 캡션 개수", len(docio.captions(o, "figure")), len(docio.captions(n, "figure"))),
                       ("표 캡션 개수", len(docio.captions(o, "table")), len(docio.captions(n, "table"))),
                       ("참고문헌 개수", len([x for x in orf if x["type"] == "para"]), len([x for x in nrf if x["type"] == "para"]))]:
        if a == b:
            add(name, "PASS", f"{a} = {b}")
        elif b < a:
            add(name, "FAIL", f"원본 {a} → 결과 {b} (줄어듦)")
        else:
            add(name, "WARN", f"원본 {a} → 결과 {b} (늘어남 — 형식 변환 부산물인지 확인)")
    if o.kind != n.kind:
        add("형식 차이", "WARN", f"{o.kind} → {n.kind}: 수식·표 개수는 형식별 세는 방식이 달라 오차 가능")

    # 인용
    if o.kind == "tex" and n.kind == "tex":
        oc, nc = set(o.tex_cites), set(n.tex_cites)
    else:
        oc = set(docio.numeric_citations(of + ob)) or set(o.tex_cites)
        nc = set(docio.numeric_citations(nf + nb)) or set(n.tex_cites)
    if oc or nc:
        if type(next(iter(oc), 0)) is not type(next(iter(nc), 0)):
            add("인용", "WARN", f"인용 방식이 다름 (원본 {len(oc)}종, 결과 {len(nc)}종) — 대응표(changes.md)로 확인")
        elif oc == nc:
            add("인용", "PASS", f"{len(oc)}종 동일")
        else:
            add("인용", "FAIL", f"사라진 인용 {sorted(oc - nc)[:20]} / 새 인용 {sorted(nc - oc)[:20]}")

    # 수치
    on, nn = numbers(of + ob), numbers(nf + nb)
    missing = on - nn
    added = nn - on
    if missing:
        add("수치", "FAIL", f"결과에서 사라졌거나 횟수가 줄어든 수치 {dict(list(missing.items())[:30])}")
    else:
        add("수치", "PASS", f"원본 수치 {sum(on.values())}개 모두 존재")
    if added:
        add("수치(추가)", "WARN", f"원본에 없던 수치 {dict(list(added.items())[:30])}")

    # 초록
    oa, na = docio.abstracts(o), docio.abstracts(n)
    for label, text in oa:
        lg = docio.lang_of(text)
        match = next((t for l, t in na if docio.lang_of(t) == lg), None)
        if match is None:
            add(f"초록({label})", "FAIL", "결과에서 같은 언어의 초록을 찾지 못함")
        elif norm_sent(match) == norm_sent(text):
            add(f"초록({label})", "PASS", "동일")
        else:
            add(f"초록({label})", "WARN", "문장이 바뀜 — 축약은 proposals.md 로만 해야 함. 의도된 변경인지 확인")

    # 본문 문장
    new_norm = {norm_sent(s) for s in sentences(nf + nb)}
    new_blob = norm_sent(strip_refs(" ".join(b["text"] for b in nf + nb)))
    lost = [s for s in sentences(ob) if norm_sent(s) not in new_norm and norm_sent(s) not in new_blob]
    total = len(sentences(ob))
    if not lost:
        add("본문 문장", "PASS", f"{total}문장 모두 보존")
    else:
        ratio = len(lost) / max(total, 1)
        add("본문 문장", "FAIL" if ratio > 0.02 else "WARN",
            f"{len(lost)}/{total} 문장이 그대로 없음 (예: " + " / ".join(x[:60] for x in lost[:5]) + ")")

    overall = "FAIL" if any(r["status"] == "FAIL" for r in rows) else "PASS"
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(dict(result=overall, rows=rows, lost_sentences=lost,
                                                         missing_numbers=dict(missing), added_numbers=dict(added)),
                                                    ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"# 내용 보존 검사", "", f"- 원본: `{args.orig}`", f"- 결과: `{args.new}`", f"- RESULT: **{overall}**", "",
             "| 항목 | 판정 | 내용 |", "|---|---|---|"]
    lines += [f"| {r['item']} | {r['status']} | {str(r['detail']).replace('|', '/')} |" for r in rows]
    if lost:
        lines += ["", "## 그대로 남지 않은 원본 문장", ""] + [f"- {s}" for s in lost[:50]]
    out.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    sys.exit(1 if overall == "FAIL" else 0)


if __name__ == "__main__":
    main()
