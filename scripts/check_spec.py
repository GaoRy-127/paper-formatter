#!/usr/bin/env python3
"""spec.yaml 의 check 규칙을 결과 문서에 대해 자동 검사한다.

사용: python scripts/check_spec.py --spec journals/<j>/spec.yaml --doc output/<j>/paper.docx [--pdf paper.pdf] --out output/<j>/_auto_check
결과: <out>.md, <out>.json  / FAIL 이 있으면 exit code 1
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

sys.path.insert(0, str(Path(__file__).resolve().parent))
import docio  # noqa: E402

PASS, FAIL, WARN, MANUAL = "PASS", "FAIL", "WARN", "MANUAL"


def _pick(items, lang, text_of=lambda x: x):
    if lang in (None, "any"):
        return items
    return [x for x in items if docio.lang_of(text_of(x)) == lang]


def _range(val, c):
    lo, hi = c.get("min"), c.get("max")
    if hi is not None and val > hi:
        return FAIL, f"{val} > 최대 {hi}"
    if lo is not None and val < lo:
        return FAIL, f"{val} < 최소 {lo}"
    return PASS, f"{val} (기준 {lo if lo is not None else '-'}~{hi if hi is not None else '-'})"


def count_pages(doc_path: Path, pdf: Path | None):
    try:
        from pypdf import PdfReader
    except ImportError:
        return None, "pypdf 미설치"
    if pdf and pdf.exists():
        return len(PdfReader(str(pdf)).pages), f"{pdf.name}"
    if doc_path.suffix.lower() == ".tex":
        cand = doc_path.with_suffix(".pdf")
        if cand.exists():
            return len(PdfReader(str(cand)).pages), cand.name
        return None, "PDF 없음 (latexmk 로 컴파일 후 --pdf 지정)"
    if doc_path.suffix.lower() == ".docx":
        soffice = shutil.which("soffice") or shutil.which("libreoffice")
        if not soffice:
            return None, "LibreOffice 없음 — Word 에서 쪽수 직접 확인"
        with tempfile.TemporaryDirectory() as td:
            subprocess.run([soffice, "--headless", "--convert-to", "pdf", "--outdir", td, str(doc_path)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=180)
            out = Path(td) / (doc_path.stem + ".pdf")
            if out.exists():
                return len(PdfReader(str(out)).pages), "LibreOffice 변환 (Word 와 1쪽 정도 차이 날 수 있음)"
        return None, "PDF 변환 실패"
    return None, "쪽수 계산 불가 형식"


def numbering(doc, target):
    caps = docio.captions(doc, target)
    if not caps:
        return WARN, f"{target} 캡션을 찾지 못함 (캡션 형식이 다르거나 그림/표가 없음)"
    nums = [n for n, _ in caps]
    expected = list(range(1, len(nums) + 1))
    msgs, status = [], PASS
    if nums != expected:
        status = FAIL
        msgs.append(f"번호 순서 {nums} (기대 {expected})")
    if doc.kind != "tex":
        _, body, _ = docio.split_sections(doc)
        body_text = " ".join(b["text"] for b in body if b["type"] == "para")
        pat = r"(fig\.?|figure|그림)\s*(\d+)" if target == "figure" else r"(table|표)\s*(\d+)"
        mentioned = {int(m.group(2)) for m in re.finditer(pat, body_text, re.I)}
        # 범위 언급 "Figs. 2-4" 도 처리
        rng = r"(figs?\.?|figures|그림)\s*(\d+)\s*[-–~]\s*(\d+)" if target == "figure" else r"(tables|표)\s*(\d+)\s*[-–~]\s*(\d+)"
        for m in re.finditer(rng, body_text, re.I):
            mentioned |= set(range(int(m.group(2)), int(m.group(3)) + 1))
        unref = [n for n in nums if n not in mentioned]
        if unref:
            if status == PASS:
                status = WARN
            msgs.append(f"본문에서 언급되지 않은 번호 {unref}")
    else:
        msgs.append("LaTeX 자동 번호 — \\ref 연결은 컴파일 로그로 확인")
    return status, f"{len(nums)}개. " + "; ".join(msgs) if msgs else f"{len(nums)}개, 1..{len(nums)} 연속"


def citations_match(doc):
    front, body, refs = docio.split_sections(doc)
    if doc.kind == "tex" and doc.tex_cites:
        cited = list(dict.fromkeys(doc.tex_cites))
        keys = set(doc.tex_bibkeys)
        if not keys:
            return WARN, "bib 키를 찾지 못함 (.bib 경로 확인)"
        missing = [k for k in cited if k not in keys]
        unused = [k for k in doc.tex_bibkeys if k not in set(cited)]
        st = FAIL if missing else (WARN if unused else PASS)
        return st, f"인용 키 {len(cited)}개 / 문헌 {len(keys)}개; 없는 키 {missing[:10]}; 인용 안 된 문헌 {unused[:10]}"
    cites = docio.numeric_citations(front + body)
    if not cites:
        return MANUAL, "번호식 인용 [n] 이 없음 — 저자-연도 방식이면 직접 확인"
    entries = [b for b in refs if b["type"] == "para"]
    n = len(entries)
    if n == 0:
        return FAIL, "참고문헌 목록을 찾지 못함 (제목이 References/참고문헌 인지 확인)"
    used = sorted(set(cites))
    over = [c for c in used if c > n]
    unused = [i for i in range(1, n + 1) if i not in set(cites)]
    first_order = list(dict.fromkeys(cites))
    in_order = first_order == sorted(first_order)
    st = FAIL if over else PASS
    msg = f"본문 인용 번호 {len(used)}종 / 참고문헌 {n}개"
    if over:
        msg += f"; 목록에 없는 번호 {over}"
    if unused:
        st = WARN if st == PASS else st
        msg += f"; 인용 안 된 문헌 {unused[:15]}"
    if not in_order:
        msg += "; 첫 인용 순서가 번호순이 아님 (인용순 번호 규정이면 FAIL)"
        st = WARN if st == PASS else st
    return st, msg


def run_check(rule, doc, args):
    c = rule.get("check")
    if not c:
        return MANUAL, "자동 검사 없음 — verifier 확인 필요"
    t = c.get("type")
    lang = c.get("lang")
    try:
        if t == "title_words":
            if not doc.title:
                return FAIL, "제목을 찾지 못함"
            return _range(docio.word_count(doc.title), c)
        if t in ("abstract_words", "abstract_chars"):
            abs_list = _pick(docio.abstracts(doc), lang, lambda x: x[1])
            if not abs_list:
                return FAIL, f"초록({lang or 'any'})을 찾지 못함"
            results = []
            for label, text in abs_list:
                if t == "abstract_words":
                    v = docio.word_count(text)
                else:
                    v = len(text) if c.get("include_spaces", True) else len(re.sub(r"\s", "", text))
                results.append((label, *_range(v, c)))
            st = FAIL if any(r[1] == FAIL for r in results) else PASS
            return st, "; ".join(f"[{l}] {m}" for l, _, m in results)
        if t == "keywords_count":
            kws = _pick(docio.keywords(doc), lang, lambda x: " ".join(x))
            if not kws:
                return FAIL, f"키워드({lang or 'any'}) 줄을 찾지 못함"
            res = [_range(len(k), c) for k in kws]
            st = FAIL if any(r[0] == FAIL for r in res) else PASS
            return st, "; ".join(f"{m} {k}" for (_, m), k in zip(res, kws))
        if t == "body_words":
            front, body, refs = docio.split_sections(doc)
            blocks = body if c.get("scope", "body") == "body" else front + body
            return _range(sum(docio.word_count(b["text"]) for b in blocks), c)
        if t == "max_pages":
            n, how = count_pages(Path(args.doc), Path(args.pdf) if args.pdf else None)
            if n is None:
                return MANUAL, how
            st, m = _range(n, {"max": c.get("max"), "min": c.get("min")})
            return st, f"{m} ({how})"
        if t == "sections_order":
            heads = [docio.norm_heading(b["text"]) for b in doc.blocks if b["type"] == "heading" and b["level"] == 1]
            heads += [b["text"] for b in doc.blocks if b["type"] == "para" and docio.REFERENCES_RE.match(b["text"])]
            pos, found = -1, []
            for pat in c.get("required", []):
                idx = next((i for i, h in enumerate(heads) if re.search(pat, h, re.I)), None)
                if idx is None:
                    return FAIL, f"'{pat}' 에 맞는 1수준 제목 없음. 현재 제목: {heads}"
                if idx < pos:
                    return FAIL, f"'{pat}' 순서가 앞 항목보다 앞섬. 현재 제목: {heads}"
                pos = idx
                found.append(heads[idx])
            return PASS, " → ".join(found)
        if t == "contains":
            pool = [b["text"] for b in doc.blocks if c.get("scope", "any") == "any" or b["type"] == "heading"]
            hit = next((x for x in pool if re.search(c["pattern"], x, re.I)), None)
            return (PASS, f"발견: '{hit[:60]}'") if hit else (FAIL, f"'{c['pattern']}' 없음")
        if t == "figure_numbering":
            return numbering(doc, "figure")
        if t == "table_numbering":
            return numbering(doc, "table")
        if t == "caption_format":
            caps = docio.captions(doc, c.get("target", "figure"))
            if doc.kind == "tex":
                return MANUAL, "LaTeX 는 캡션 접두어를 클래스가 만듦 — PDF 에서 확인"
            if not caps:
                return WARN, "캡션 없음"
            bad = [txt[:50] for _, txt in caps if not re.match(c["regex"], txt)]
            return (FAIL, f"{len(bad)}/{len(caps)}개 형식 불일치: {bad[:5]}") if bad else (PASS, f"{len(caps)}개 모두 일치")
        if t == "citations_match":
            return citations_match(doc)
        if t == "references_count":
            _, _, refs = docio.split_sections(doc)
            return _range(len([b for b in refs if b["type"] == "para"]), c)
        if t == "docx_styles_used":
            if doc.kind != "docx":
                return MANUAL, "docx 전용 검사"
            missing = [s for s in c.get("styles", []) if s not in doc.style_names]
            return (FAIL, f"쓰이지 않은 양식 스타일 {missing}; 사용 중 스타일 {sorted(doc.style_names)[:20]}") if missing \
                else (PASS, "모두 사용됨")
        return MANUAL, f"지원하지 않는 check type '{t}'"
    except Exception as e:  # 검사 하나 실패가 전체를 막지 않도록
        return MANUAL, f"검사 중 오류: {e!r}"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--spec", required=True)
    ap.add_argument("--doc", required=True)
    ap.add_argument("--pdf")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    spec = yaml.safe_load(Path(args.spec).read_text(encoding="utf-8"))
    doc = docio.load(args.doc, spec)
    rows = []
    for r in spec.get("rules", []):
        st, msg = run_check(r, doc, args)
        rows.append(dict(id=r.get("id"), category=r.get("category"), rule=r.get("rule"), status=st, detail=msg))

    counts = {s: sum(1 for r in rows if r["status"] == s) for s in (PASS, FAIL, WARN, MANUAL)}
    overall = FAIL if counts[FAIL] else PASS
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".json").write_text(json.dumps(dict(result=overall, counts=counts, rows=rows,
                                                         doc=str(args.doc), spec=str(args.spec)),
                                                    ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"# 자동 규칙 검사: {spec.get('journal', '')}", "",
             f"- 문서: `{args.doc}`", f"- RESULT: **{overall}** — " + ", ".join(f"{k} {v}" for k, v in counts.items()), "",
             "| id | 판정 | 규칙 | 측정/근거 |", "|---|---|---|---|"]
    for r in rows:
        lines.append(f"| {r['id']} | {r['status']} | {str(r['rule']).replace('|', '/')} | {str(r['detail']).replace('|', '/')} |")
    out.with_suffix(".md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))
    sys.exit(1 if overall == FAIL else 0)


if __name__ == "__main__":
    main()
