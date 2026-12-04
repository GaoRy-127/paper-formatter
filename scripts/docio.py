"""문서(docx / tex / md)를 공통 블록 구조로 읽는 모듈.

Block: dict(type='heading'|'para'|'title'|'caption', level=int, text=str, style=str, in_table=bool)
Doc  : blocks + equations/images/tables 개수 + (tex) cite 키 / bibitem 키
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

HANGUL = re.compile(r"[\uac00-\ud7a3]")
LATIN = re.compile(r"[A-Za-z]")

ABSTRACT_RE = re.compile(
    r"^\s*(abstract|summary|요\s*약|초\s*록|국문\s*초록|영문\s*초록)\s*[:：.\-—]?\s*(.*)$", re.I | re.S)
KEYWORDS_RE = re.compile(
    r"^\s*(key\s*-?\s*words?|index\s+terms|주\s*제\s*어|키\s*워\s*드|핵\s*심\s*어)\s*[:：.\-—]?\s*(.*)$", re.I | re.S)
REFERENCES_RE = re.compile(r"^\s*([0-9IVX]+\.?\s*)?(references?|bibliography|참\s*고\s*문\s*헌)\s*$", re.I)
FIG_CAP_RE = re.compile(r"^\s*(fig\.?|figure|그림)\s*(\d+)", re.I)
TBL_CAP_RE = re.compile(r"^\s*(table|표)\s*(\d+)", re.I)
# 스타일 정보 없이 캡션으로 볼 조건: 번호 뒤에 . : 등 구분자 ("Table 1 lists ..." 같은 본문 문장 제외)
CAP_STRICT_RE = re.compile(r"^\s*(fig\.?|figure|그림|table|표)\s*\d+\s*[.:：)\-—]", re.I)
HEADING_NUM_RE = re.compile(r"^\s*((\d+(\.\d+)*)|[IVXⅠ-Ⅻ]+)[.)]?\s+")


@dataclass
class Doc:
    path: Path
    kind: str
    blocks: list = field(default_factory=list)
    equations: int = 0
    images: int = 0
    tables: int = 0
    tex_cites: list = field(default_factory=list)      # tex: \cite 키 (순서대로)
    tex_bibkeys: list = field(default_factory=list)    # tex: \bibitem 키 또는 .bib 키
    title: str = ""
    style_names: set = field(default_factory=set)


def lang_of(text: str) -> str:
    h, l = len(HANGUL.findall(text)), len(LATIN.findall(text))
    if h == 0 and l == 0:
        return "any"
    return "ko" if h >= l * 0.3 else "en"


def norm_heading(text: str) -> str:
    return HEADING_NUM_RE.sub("", text).strip()


# ---------------------------------------------------------------- docx
def _style_level(style, qn) -> int:
    """스타일(또는 기반 스타일)에 정의된 개요 수준."""
    seen = 0
    while style is not None and seen < 10:
        ppr = style.element.pPr
        if ppr is not None:
            ol = ppr.find(qn("w:outlineLvl"))
            if ol is not None:
                try:
                    v = int(ol.get(qn("w:val")))
                    return v + 1 if v < 9 else 0
                except (TypeError, ValueError):
                    return 0
        style = style.base_style
        seen += 1
    return 0


def _load_docx(path: Path, heading_styles: dict | None = None) -> Doc:
    import docx
    from docx.oxml.ns import qn
    from docx.text.paragraph import Paragraph

    d = docx.Document(str(path))
    doc = Doc(path, "docx")
    body = d.element.body
    W_T, W_TBL = qn("w:t"), qn("w:tbl")
    for p_el in body.iter(qn("w:p")):
        para = Paragraph(p_el, d)
        text = "".join(t.text or "" for t in p_el.iter(W_T)).strip()
        try:
            style = para.style.name if para.style is not None else ""
        except Exception:
            style = ""
        in_table = any(a.tag == W_TBL for a in p_el.iterancestors())
        if text:
            doc.style_names.add(style)
        if not text:
            continue
        level = 0
        m = re.match(r"^(heading|제목)\s*(\d)", style, re.I)
        if heading_styles and style in heading_styles:
            level = heading_styles[style]
        elif m:
            level = int(m.group(2))
        else:
            ol = p_el.find(f"{qn('w:pPr')}/{qn('w:outlineLvl')}")
            if ol is not None:
                try:
                    level = int(ol.get(qn("w:val"))) + 1
                except (TypeError, ValueError):
                    level = 0
            if not level and para.style is not None:
                level = _style_level(para.style, qn)
        if re.match(r"^(title|제목\s*$|논문\s*제목)", style, re.I) and not doc.title:
            doc.blocks.append(dict(type="title", level=0, text=text, style=style, in_table=in_table))
            doc.title = text
        elif level and level < 9 and not in_table:
            doc.blocks.append(dict(type="heading", level=level, text=text, style=style, in_table=False))
        elif re.search(r"caption|캡션", style, re.I) or CAP_STRICT_RE.match(text):
            is_cap = bool(FIG_CAP_RE.match(text) or TBL_CAP_RE.match(text)) and len(text) < 400
            doc.blocks.append(dict(type="caption" if is_cap else "para", level=0, text=text,
                                   style=style, in_table=in_table))
        else:
            doc.blocks.append(dict(type="para", level=0, text=text, style=style, in_table=in_table))
    if not doc.title:
        for b in doc.blocks:
            if b["type"] == "para" and not b["in_table"]:
                doc.title = b["text"]
                break
    # 수식: oMathPara 1개 = 1식, 그 밖의 독립 oMath 도 1식
    M_PARA, M_MATH = qn("m:oMathPara"), qn("m:oMath")
    doc.equations = sum(1 for _ in body.iter(M_PARA))
    doc.equations += sum(1 for m in body.iter(M_MATH)
                         if not any(a.tag == M_PARA for a in m.iterancestors()))
    doc.images = sum(1 for el in body.iter() if isinstance(el.tag, str) and el.tag.endswith("}blip"))
    doc.tables = sum(1 for t in body.iter(W_TBL)
                     if not any(a.tag == W_TBL for a in t.iterancestors()))
    return doc


# ---------------------------------------------------------------- tex
_TEX_STRIP_ARG = re.compile(r"\\(label|ref|eqref|cref|Cref|autoref|cite[pt]?|citep|citet|url|includegraphics|usepackage|input|bibliographystyle|bibliography)\*?(\[[^\]]*\])*\{[^}]*\}")
_TEX_CMD_KEEP = re.compile(r"\\(textbf|textit|emph|underline|textrm|textsf|texttt|mathrm|text|footnote)\{([^{}]*)\}")
_TEX_CMD = re.compile(r"\\[A-Za-z@]+\*?(\[[^\]]*\])?")


def tex_to_text(s: str) -> str:
    s = _TEX_STRIP_ARG.sub(" ", s)
    s = re.sub(r"\$\$.*?\$\$|\\\[.*?\\\]", " ", s, flags=re.S)
    s = re.sub(r"(?<!\\)\$.*?(?<!\\)\$", " ", s, flags=re.S)
    for _ in range(3):
        s = _TEX_CMD_KEEP.sub(r"\2", s)
    s = s.replace("\\%", "%").replace("~", " ").replace("\\&", "&").replace("--", "–")
    s = _TEX_CMD.sub(" ", s)
    s = s.replace("{", "").replace("}", "")
    return re.sub(r"\s+", " ", s).strip()


def _braced(s: str, start: int) -> tuple[str, int]:
    """s[start] == '{' 인 위치에서 짝이 맞는 중괄호 내용을 반환."""
    depth, i = 0, start
    while i < len(s):
        c = s[i]
        if c == "{" and (i == 0 or s[i - 1] != "\\"):
            depth += 1
        elif c == "}" and s[i - 1] != "\\":
            depth -= 1
            if depth == 0:
                return s[start + 1:i], i + 1
        i += 1
    return s[start + 1:], len(s)


def _load_tex(path: Path) -> Doc:
    raw = path.read_text(encoding="utf-8", errors="replace")
    raw = re.sub(r"(?<!\\)%.*", "", raw)
    # \input / \include 1단계 펼치기
    def _inc(m):
        p = (path.parent / m.group(2)).with_suffix(".tex") if not m.group(2).endswith(".tex") else path.parent / m.group(2)
        return p.read_text(encoding="utf-8", errors="replace") if p.exists() else ""
    raw = re.sub(r"\\(input|include)\{([^}]+)\}", _inc, raw)
    doc = Doc(path, "tex")
    mt = re.search(r"\\title(\[[^\]]*\])?\{", raw)
    if mt:
        doc.title = tex_to_text(_braced(raw, mt.end() - 1)[0])
        doc.blocks.append(dict(type="title", level=0, text=doc.title, style="\\title", in_table=False))
    body = raw
    m = re.search(r"\\begin\{document\}(.*?)\\end\{document\}", raw, re.S)
    if m:
        body = m.group(1)

    doc.equations = len(re.findall(r"\\begin\{(equation|align|eqnarray|gather|multline)\*?\}", body)) \
        + len(re.findall(r"\\\[", body)) + len(re.findall(r"\$\$", body)) // 2
    doc.images = len(re.findall(r"\\includegraphics", body))
    doc.tables = len(re.findall(r"\\begin\{(tabular|tabularx|longtable)\*?\}", body))
    for cm in re.finditer(r"\\cite[a-zA-Z]*\*?(\[[^\]]*\])*\{([^}]*)\}", body):
        doc.tex_cites += [k.strip() for k in cm.group(2).split(",") if k.strip()]
    doc.tex_bibkeys = re.findall(r"\\bibitem(?:\[[^\]]*\])?\{([^}]+)\}", body)
    if not doc.tex_bibkeys:
        bm = re.search(r"\\(bibliography|addbibresource)\{([^}]+)\}", raw)
        if bm:
            for name in bm.group(2).split(","):
                bib = path.parent / (name.strip() if name.strip().endswith(".bib") else name.strip() + ".bib")
                if bib.exists():
                    doc.tex_bibkeys += re.findall(r"@\w+\s*\{\s*([^,\s]+)\s*,", bib.read_text(encoding="utf-8", errors="replace"))

    fig_n = tbl_n = 0
    tokens = re.split(r"(\\(?:sub)*section\*?\{|\\begin\{abstract\}.*?\\end\{abstract\}|\\begin\{(?:IEEE)?keywords\}.*?\\end\{(?:IEEE)?keywords\}|\\keywords\{|\\begin\{(?:figure|table)\*?\}.*?\\end\{(?:figure|table)\*?\}|\\begin\{thebibliography\}|\\bibliography\{[^}]*\}|\\printbibliography)", body, flags=re.S)
    i = 0
    pending_rest = ""
    while i < len(tokens):
        t = tokens[i]
        if t is None:
            i += 1
            continue
        if re.match(r"\\(sub)*section\*?\{", t):
            level = t.count("sub") + 1
            rest = tokens[i + 1] if i + 1 < len(tokens) else ""
            title, end = _braced("{" + rest, 0)
            doc.blocks.append(dict(type="heading", level=level, text=tex_to_text(title), style="\\section", in_table=False))
            tokens[i + 1] = rest[end - 1:] if i + 1 < len(tokens) else ""
        elif t.startswith("\\begin{abstract}"):
            doc.blocks.append(dict(type="heading", level=1, text="Abstract", style="abstract", in_table=False))
            doc.blocks.append(dict(type="para", level=0, text=tex_to_text(t[len("\\begin{abstract}"):-len("\\end{abstract}")]), style="abstract", in_table=False))
        elif re.match(r"\\begin\{(IEEE)?keywords\}", t):
            inner = re.sub(r"\\(begin|end)\{(IEEE)?keywords\}", "", t)
            doc.blocks.append(dict(type="para", level=0, text="Keywords: " + tex_to_text(inner), style="keywords", in_table=False))
        elif t == "\\keywords{":
            rest = tokens[i + 1] if i + 1 < len(tokens) else ""
            kw, end = _braced("{" + rest, 0)
            doc.blocks.append(dict(type="para", level=0, text="Keywords: " + tex_to_text(kw), style="keywords", in_table=False))
            tokens[i + 1] = rest[end - 1:]
        elif re.match(r"\\begin\{(figure|table)", t):
            kind = "figure" if t.startswith("\\begin{figure") else "table"
            cm = re.search(r"\\caption(\[[^\]]*\])?\{", t)
            cap = tex_to_text(_braced(t, cm.end() - 1)[0]) if cm else ""
            if kind == "figure":
                fig_n += 1
                txt = f"Figure {fig_n}. {cap}"
            else:
                tbl_n += 1
                txt = f"Table {tbl_n}. {cap}"
            doc.blocks.append(dict(type="caption", level=0, text=txt, style="\\caption(auto)", in_table=False))
            for tm in re.finditer(r"\\begin\{(tabular|tabularx|longtable)\*?\}(.*?)\\end\{\1\*?\}", t, re.S):
                cells = tex_to_text(re.sub(r"\\\\|&|\\hline|\\(top|mid|bottom)rule", " ", tm.group(2)))
                if cells:
                    doc.blocks.append(dict(type="para", level=0, text=cells, style="tabular", in_table=True))
        elif t.startswith("\\begin{thebibliography}") or t.startswith("\\bibliography") or t.startswith("\\printbibliography"):
            doc.blocks.append(dict(type="heading", level=1, text="References", style="bib", in_table=False))
            rest = tokens[i + 1] if i + 1 < len(tokens) else ""
            for item in re.split(r"\\bibitem", rest)[1:]:
                doc.blocks.append(dict(type="para", level=0, text=tex_to_text(item), style="bibitem", in_table=False))
            if t.startswith("\\bibliography") or t.startswith("\\printbibliography"):
                for k in doc.tex_bibkeys:
                    doc.blocks.append(dict(type="para", level=0, text=f"[bib] {k}", style="bibitem", in_table=False))
            i += 2
            continue
        else:
            for chunk in re.split(r"\n\s*\n", t):
                txt = tex_to_text(chunk)
                if txt and not re.fullmatch(r"[\W\d_]*", txt):
                    doc.blocks.append(dict(type="para", level=0, text=txt, style="", in_table=False))
        i += 1
    return doc


# ---------------------------------------------------------------- md
def _load_md(path: Path) -> Doc:
    raw = path.read_text(encoding="utf-8", errors="replace")
    doc = Doc(path, "md")
    doc.equations = len(re.findall(r"\$\$", raw)) // 2
    doc.images = len(re.findall(r"!\[[^\]]*\]\([^)]+\)", raw))
    doc.tables = len(re.findall(r"^\s*\|?\s*:?-{3,}", raw, re.M))
    for chunk in re.split(r"\n\s*\n", raw):
        chunk = chunk.strip()
        if not chunk:
            continue
        m = re.match(r"^(#{1,6})\s+(.*)", chunk)
        if m and "\n" not in chunk:
            if len(m.group(1)) == 1 and not doc.title and not any(b["type"] == "heading" for b in doc.blocks):
                doc.title = m.group(2).strip()
                doc.blocks.append(dict(type="title", level=0, text=doc.title, style="#", in_table=False))
            else:
                doc.blocks.append(dict(type="heading", level=len(m.group(1)), text=m.group(2).strip(), style="#", in_table=False))
            continue
        im = re.match(r"^!\[([^\]]*)\]", chunk)
        text = im.group(1) if im else re.sub(r"\s+", " ", chunk)
        typ = "caption" if CAP_STRICT_RE.match(text) and len(text) < 400 else "para"
        doc.blocks.append(dict(type=typ, level=0, text=text, style="", in_table=chunk.startswith("|")))
    return doc


def heading_styles_from_spec(spec: dict | None) -> dict:
    """spec.yaml style_map 에서 'Heading N' → 양식 스타일 이름을 뽑아 {양식스타일: N}."""
    out = {}
    for k, v in ((spec or {}).get("style_map") or {}).items():
        m = re.match(r"heading\s*(\d)", str(k), re.I)
        if m and v:
            out.setdefault(str(v), int(m.group(1)))
    return out


def load(path, spec: dict | None = None) -> Doc:
    path = Path(path)
    ext = path.suffix.lower()
    if ext == ".docx":
        return _load_docx(path, heading_styles_from_spec(spec))
    if ext == ".tex":
        return _load_tex(path)
    if ext in (".md", ".markdown", ".txt"):
        return _load_md(path)
    raise SystemExit(f"지원하지 않는 형식: {path} (docx / tex / md 만 지원. HWP 는 DOCX 로 저장해서 넣으세요)")


# ---------------------------------------------------------------- 공통 추출
def split_sections(doc: Doc):
    """(front, body, refs) 블록 리스트로 나눔. front = 첫 본문 제목 이전(제목·초록·키워드)."""
    blocks = doc.blocks
    ref_idx = next((i for i, b in enumerate(blocks)
                    if (b["type"] == "heading" or (b["type"] == "para" and len(b["text"]) < 40))
                    and REFERENCES_RE.match(b["text"])), None)
    end = ref_idx if ref_idx is not None else len(blocks)
    refs = []
    if ref_idx is not None:
        for b in blocks[ref_idx + 1:]:
            if b["type"] == "heading" and b["level"] == 1:
                break
            refs.append(b)
    first_body = None
    for i, b in enumerate(blocks[:end]):
        if b["type"] == "heading" and not ABSTRACT_RE.match(b["text"]) and not KEYWORDS_RE.match(b["text"]):
            first_body = i
            break
    if first_body is None:
        first_body = 0
    return blocks[:first_body], blocks[first_body:end], refs


def abstracts(doc: Doc) -> list[tuple[str, str]]:
    """[(label, text)] — 국문/영문 초록이 따로 있으면 여러 개."""
    out = []
    blocks = doc.blocks
    i = 0
    while i < len(blocks):
        b = blocks[i]
        m = ABSTRACT_RE.match(b["text"]) if len(b["text"]) < 3000 else None
        if m and (b["type"] in ("heading", "para")) and (len(m.group(2).strip()) > 20 or len(b["text"]) < 30):
            label = m.group(1)
            parts = [m.group(2).strip()] if m.group(2).strip() else []
            j = i + 1
            if not parts or b["type"] == "heading":
                while j < len(blocks):
                    nb = blocks[j]
                    if nb["type"] in ("heading", "title") or KEYWORDS_RE.match(nb["text"]) or ABSTRACT_RE.match(nb["text"]) and len(nb["text"]) < 30:
                        break
                    if nb["type"] == "para":
                        parts.append(nb["text"])
                    j += 1
            out.append((label, " ".join(parts).strip()))
            i = j
            continue
        if b.get("style", "").lower() == "abstract" and b["type"] == "para":
            out.append(("Abstract", b["text"]))
        i += 1
    return [(l, t) for l, t in out if t]


def keywords(doc: Doc) -> list[list[str]]:
    out = []
    for b in doc.blocks:
        if b["type"] != "para" or len(b["text"]) > 600:
            continue
        m = KEYWORDS_RE.match(b["text"])
        if m and m.group(2).strip():
            items = [k.strip(" .") for k in re.split(r"[,;·∙•、]|\s{2,}", m.group(2)) if k.strip(" .")]
            out.append(items)
    return out


def captions(doc: Doc, target: str) -> list[tuple[int, str]]:
    rx = FIG_CAP_RE if target == "figure" else TBL_CAP_RE
    res = []
    for b in doc.blocks:
        if b["type"] == "caption":
            m = rx.match(b["text"])
            if m:
                res.append((int(m.group(2)), b["text"]))
    return res


def expand_cites(s: str) -> list[int]:
    nums = []
    for part in re.split(r"\s*,\s*", s):
        m = re.match(r"^(\d+)\s*[-–~]\s*(\d+)$", part)
        if m:
            a, b = int(m.group(1)), int(m.group(2))
            if 0 < b - a < 200:
                nums += list(range(a, b + 1))
        elif part.strip().isdigit():
            nums.append(int(part))
    return nums


NUM_CITE_RE = re.compile(r"\[(\d+(?:\s*[-–~,]\s*\d+)*)\]")


def numeric_citations(blocks) -> list[int]:
    out = []
    for b in blocks:
        for m in NUM_CITE_RE.finditer(b["text"]):
            out += expand_cites(m.group(1))
    return out


def word_count(text: str) -> int:
    return len(re.findall(r"[^\s]+", text))
