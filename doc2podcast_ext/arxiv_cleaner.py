"""arXiv LaTeX and equation-to-speech cleaner for TTS preparation."""

from __future__ import annotations

import re
import unicodedata

__all__ = ["clean_latex_for_tts", "latex_math_to_speech"]

# ---------------------------------------------------------------------------
# Symbol & Command Tables
# ---------------------------------------------------------------------------

_GREEK_MACROS: dict[str, str] = {
    # Lowercase
    "alpha": "alpha",
    "beta": "beta",
    "gamma": "gamma",
    "delta": "delta",
    "epsilon": "epsilon",
    "varepsilon": "epsilon",
    "zeta": "zeta",
    "eta": "eta",
    "theta": "theta",
    "vartheta": "theta",
    "iota": "iota",
    "kappa": "kappa",
    "varkappa": "kappa",
    "lambda": "lambda",
    "mu": "mu",
    "nu": "nu",
    "xi": "xi",
    "pi": "pi",
    "varpi": "pi",
    "rho": "rho",
    "varrho": "rho",
    "sigma": "sigma",
    "varsigma": "sigma",
    "tau": "tau",
    "upsilon": "upsilon",
    "phi": "phi",
    "varphi": "phi",
    "chi": "chi",
    "psi": "psi",
    "omega": "omega",
    # Uppercase
    "Gamma": "Gamma",
    "varGamma": "Gamma",
    "Delta": "Delta",
    "varDelta": "Delta",
    "Theta": "Theta",
    "varTheta": "Theta",
    "Lambda": "Lambda",
    "varLambda": "Lambda",
    "Xi": "Xi",
    "varXi": "Xi",
    "Pi": "Pi",
    "varPi": "Pi",
    "Sigma": "Sigma",
    "varSigma": "Sigma",
    "Upsilon": "Upsilon",
    "varUpsilon": "Upsilon",
    "Phi": "Phi",
    "varPhi": "Phi",
    "Psi": "Psi",
    "varPsi": "Psi",
    "Omega": "Omega",
    "varOmega": "Omega",
}

_UNICODE_GREEK: dict[str, str] = {
    "α": "alpha",
    "β": "beta",
    "γ": "gamma",
    "δ": "delta",
    "ε": "epsilon",
    "ϵ": "epsilon",
    "ζ": "zeta",
    "η": "eta",
    "θ": "theta",
    "ϑ": "theta",
    "ι": "iota",
    "κ": "kappa",
    "λ": "lambda",
    "μ": "mu",
    "ν": "nu",
    "ξ": "xi",
    "π": "pi",
    "ρ": "rho",
    "σ": "sigma",
    "ς": "sigma",
    "τ": "tau",
    "υ": "upsilon",
    "φ": "phi",
    "ϕ": "phi",
    "χ": "chi",
    "ψ": "psi",
    "ω": "omega",
    "Γ": "Gamma",
    "Δ": "Delta",
    "Θ": "Theta",
    "Λ": "Lambda",
    "Ξ": "Xi",
    "Π": "Pi",
    "Σ": "Sigma",
    "Υ": "Upsilon",
    "Φ": "Phi",
    "Ψ": "Psi",
    "Ω": "Omega",
}

_MATH_SYMBOLS: dict[str, str] = {
    # Relations
    "leq": "less than or equal to",
    "le": "less than or equal to",
    "leqslant": "less than or equal to",
    "geq": "greater than or equal to",
    "ge": "greater than or equal to",
    "geqslant": "greater than or equal to",
    "neq": "not equal to",
    "ne": "not equal to",
    "approx": "approximately equal to",
    "thickapprox": "approximately equal to",
    "simeq": "approximately equal to",
    "sim": "similar to",
    "thicksim": "similar to",
    "cong": "congruent to",
    "equiv": "equivalent to",
    "triangleq": "defined as",
    "coloneqq": "defined as",
    "defeq": "defined as",
    "propto": "proportional to",
    "ll": "much less than",
    "gg": "much greater than",
    "prec": "precedes",
    "preceq": "precedes or equals",
    "succ": "succeeds",
    "succeq": "succeeds or equals",
    "perp": "perpendicular to",
    "parallel": "parallel to",
    "mid": "given",
    # Binary operators
    "pm": "plus or minus",
    "mp": "minus or plus",
    "times": "times",
    "cdot": "times",
    "div": "divided by",
    "ast": "star",
    "star": "star",
    "circ": "composed with",
    "oplus": "plus",
    "otimes": "tensor times",
    "odot": "elementwise times",
    # Sets, logic, calculus
    "in": "in",
    "notin": "not in",
    "ni": "contains",
    "subset": "subset of",
    "subseteq": "subset of or equal to",
    "supset": "superset of",
    "supseteq": "superset of or equal to",
    "cup": "union",
    "cap": "intersection",
    "setminus": "minus",
    "emptyset": "empty set",
    "varnothing": "empty set",
    "forall": "for all",
    "exists": "there exists",
    "nexists": "there does not exist",
    "land": "and",
    "wedge": "and",
    "lor": "or",
    "vee": "or",
    "lnot": "not",
    "neg": "not",
    "infty": "infinity",
    "partial": "partial",
    "nabla": "nabla",
    "hbar": "h bar",
    "ell": "l",
    "aleph": "aleph",
    "Re": "real part of",
    "Im": "imaginary part of",
    "dagger": "dagger",
    "top": "transpose",
    "intercal": "transpose",
    "prime": "prime",
    # Arrows
    "to": "to",
    "rightarrow": "to",
    "longrightarrow": "to",
    "mapsto": "maps to",
    "longmapsto": "maps to",
    "leftarrow": "from",
    "longleftarrow": "from",
    "gets": "gets",
    "leftrightarrow": "to and from",
    "longleftrightarrow": "to and from",
    "Rightarrow": "implies",
    "Longrightarrow": "implies",
    "implies": "implies",
    "Leftarrow": "is implied by",
    "Longleftarrow": "is implied by",
    "impliedby": "is implied by",
    "Leftrightarrow": "if and only if",
    "Longleftrightarrow": "if and only if",
    "iff": "if and only if",
    "uparrow": "increases",
    "downarrow": "decreases",
    # Dots
    "ldots": "...",
    "cdots": "...",
    "dots": "...",
    "vdots": "...",
    "ddots": "...",
    # Standard functions
    "sin": "sin",
    "cos": "cos",
    "tan": "tan",
    "cot": "cot",
    "sec": "sec",
    "csc": "csc",
    "arcsin": "arcsin",
    "arccos": "arccos",
    "arctan": "arctan",
    "sinh": "sinh",
    "cosh": "cosh",
    "tanh": "tanh",
    "log": "log",
    "ln": "ln",
    "exp": "exp",
    "det": "det",
    "dim": "dim",
    "ker": "ker",
    "deg": "deg",
    "gcd": "gcd",
    "Pr": "Pr",
    "bmod": "mod",
}

_BIG_OPERATORS: dict[str, str] = {
    "sum": "sum",
    "prod": "product",
    "coprod": "coproduct",
    "int": "integral",
    "iint": "double integral",
    "iiint": "triple integral",
    "oint": "contour integral",
    "bigcup": "union",
    "bigcap": "intersection",
    "bigoplus": "direct sum",
    "bigotimes": "tensor product",
    "lim": "limit",
    "limsup": "limit superior",
    "liminf": "limit inferior",
    "max": "max",
    "min": "min",
    "sup": "sup",
    "inf": "inf",
    "argmax": "arg max",
    "argmin": "arg min",
}

_MATH_SIZING_NOOPS: frozenset[str] = frozenset(
    {
        "left",
        "right",
        "middle",
        "big",
        "Big",
        "bigg",
        "Bigg",
        "bigl",
        "bigr",
        "Bigl",
        "Bigr",
        "biggl",
        "biggr",
        "Biggl",
        "Biggr",
        "bigm",
        "Bigm",
        "biggm",
        "Biggm",
        "limits",
        "nolimits",
        "displaystyle",
        "textstyle",
        "scriptstyle",
        "scriptscriptstyle",
        "notag",
        "nonumber",
        "allowbreak",
        "relax",
    }
)

_MATH_FONT_WRAPPERS: frozenset[str] = frozenset(
    {
        "mathbf",
        "mathbb",
        "mathcal",
        "mathrm",
        "mathit",
        "mathsf",
        "mathtt",
        "mathscr",
        "mathfrak",
        "boldsymbol",
        "bm",
        "operatorname",
    }
)

_MATH_TEXT_WRAPPERS: frozenset[str] = frozenset(
    {
        "text",
        "textrm",
        "textbf",
        "textit",
        "textsf",
        "texttt",
        "textsc",
        "mbox",
        "hbox",
    }
)

_MATH_ACCENT_WRAPPERS: dict[str, tuple[str, str]] = {
    "hat": ("", " hat"),
    "widehat": ("", " hat"),
    "bar": ("", " bar"),
    "overline": ("", " bar"),
    "tilde": ("", " tilde"),
    "widetilde": ("", " tilde"),
    "vec": ("vector ", ""),
    "overrightarrow": ("vector ", ""),
    "dot": ("", " dot"),
    "ddot": ("", " double dot"),
    "check": ("", " check"),
}

_STRIP_ENVIRONMENTS: frozenset[str] = frozenset(
    {
        "figure",
        "figure*",
        "subfigure",
        "wrapfigure",
        "sidewaysfigure",
        "table",
        "table*",
        "tabular",
        "tabular*",
        "tabularx",
        "longtable",
        "supertabular",
        "sidewaystable",
        "tikzpicture",
        "pgfpicture",
        "picture",
        "algorithm",
        "algorithm*",
        "algorithmic",
        "algorithm2e",
        "lstlisting",
        "minted",
        "verbatim",
        "verbatim*",
        "thebibliography",
        "filecontents",
        "filecontents*",
        "comment",
    }
)

_DISPLAY_MATH_ENVIRONMENTS: frozenset[str] = frozenset(
    {
        "equation",
        "equation*",
        "align",
        "align*",
        "aligned",
        "flalign",
        "flalign*",
        "gather",
        "gather*",
        "multline",
        "multline*",
        "eqnarray",
        "eqnarray*",
        "displaymath",
    }
)

_THEOREM_ENVIRONMENTS: dict[str, str] = {
    "theorem": "Theorem",
    "theorem*": "Theorem",
    "lemma": "Lemma",
    "lemma*": "Lemma",
    "proposition": "Proposition",
    "proposition*": "Proposition",
    "corollary": "Corollary",
    "corollary*": "Corollary",
    "definition": "Definition",
    "definition*": "Definition",
    "assumption": "Assumption",
    "assumption*": "Assumption",
    "remark": "Remark",
    "remark*": "Remark",
    "example": "Example",
    "example*": "Example",
    "proof": "Proof",
}

_CITE_COMMANDS: frozenset[str] = frozenset(
    {
        "cite",
        "citep",
        "citet",
        "citealp",
        "citealt",
        "citeauthor",
        "citeyear",
        "citeyearpar",
        "citenum",
        "parencite",
        "Parencite",
        "textcite",
        "Textcite",
        "autocite",
        "Autocite",
        "footcite",
        "smartcite",
        "supercite",
        "nocite",
        "citetext",
        "shortcite",
        "newcite",
    }
)

_STRIP_SINGLE_ARG_COMMANDS: frozenset[str] = frozenset(
    {
        "label",
        "ref",
        "eqref",
        "pageref",
        "autoref",
        "cref",
        "Cref",
        "nameref",
        "footnote",
        "footnotetext",
        "marginpar",
        "index",
        "glossary",
        "bibliography",
        "bibliographystyle",
        "documentclass",
        "usepackage",
        "RequirePackage",
        "input",
        "include",
        "includegraphics",
        "vspace",
        "hspace",
        "pagenumbering",
        "pagestyle",
        "thispagestyle",
        "author",
        "date",
        "thanks",
        "affiliation",
        "affil",
        "email",
        "keywords",
    }
)

_STRIP_TWO_ARG_COMMANDS: frozenset[str] = frozenset(
    {
        "newcommand",
        "renewcommand",
        "providecommand",
        "DeclareMathOperator",
        "setlength",
        "addtolength",
        "setcounter",
        "addtocounter",
    }
)

_SECTION_LEVELS: dict[str, int] = {
    "title": 1,
    "part": 1,
    "chapter": 1,
    "section": 2,
    "subsection": 3,
    "subsubsection": 4,
    "paragraph": 5,
    "subparagraph": 6,
}

_PROSE_UNWRAP_COMMANDS: frozenset[str] = frozenset(
    {
        "textbf",
        "textit",
        "emph",
        "texttt",
        "textrm",
        "textsf",
        "textsc",
        "textsl",
        "textup",
        "textnormal",
        "underline",
        "uline",
        "mbox",
        "hbox",
        "fbox",
        "framebox",
        "text",
        "url",
    }
)

_PROSE_NOOP_SWITCHES: frozenset[str] = frozenset(
    {
        "maketitle",
        "tableofcontents",
        "listoffigures",
        "listoftables",
        "appendix",
        "frontmatter",
        "mainmatter",
        "backmatter",
        "onecolumn",
        "twocolumn",
        "centering",
        "raggedright",
        "raggedleft",
        "noindent",
        "indent",
        "newpage",
        "clearpage",
        "cleardoublepage",
        "pagebreak",
        "nopagebreak",
        "linebreak",
        "nolinebreak",
        "allowbreak",
        "hfill",
        "vfill",
        "bigskip",
        "medskip",
        "smallskip",
        "bf",
        "it",
        "rm",
        "sc",
        "tt",
        "sl",
        "em",
        "bfseries",
        "itshape",
        "rmfamily",
        "sffamily",
        "ttfamily",
        "scshape",
        "slshape",
        "upshape",
        "mdseries",
        "normalfont",
        "tiny",
        "scriptsize",
        "footnotesize",
        "small",
        "normalsize",
        "large",
        "Large",
        "LARGE",
        "huge",
        "Huge",
        "protect",
        "relax",
        "makeatletter",
        "makeatother",
        "qed",
    }
)

_ACCENT_COMBINING: dict[str, str] = {
    "'": "\u0301",
    "`": "\u0300",
    "^": "\u0302",
    '"': "\u0308",
    "~": "\u0303",
    "=": "\u0304",
    ".": "\u0307",
    "u": "\u0306",
    "v": "\u030c",
    "H": "\u030b",
    "c": "\u0327",
    "r": "\u030a",
}


# ---------------------------------------------------------------------------
# Low-level Balanced Scanning Helpers
# ---------------------------------------------------------------------------


def _is_escaped(text: str, index: int) -> bool:
    """Return True if text[index] is preceded by an odd number of backslashes."""
    backslashes = 0
    pos = index - 1
    while pos >= 0 and text[pos] == "\\":
        backslashes += 1
        pos -= 1
    return (backslashes % 2) == 1


def _skip_ws(text: str, pos: int, *, allow_newline: bool = True) -> int:
    """Advance pos past spaces, tabs, and optionally single newlines (never blank lines)."""
    n = len(text)
    saw_newline = False
    while pos < n:
        ch = text[pos]
        if ch in (" ", "\t"):
            pos += 1
        elif allow_newline and ch == "\n" and not saw_newline:
            saw_newline = True
            pos += 1
        else:
            break
    return pos


def _read_command_name(text: str, slash_pos: int) -> tuple[str, int]:
    """Read a TeX command starting at text[slash_pos] == '\\'."""
    n = len(text)
    pos = slash_pos + 1
    if pos >= n:
        return "", pos
    if text[pos].isalpha():
        end = pos
        while end < n and text[end].isalpha():
            end += 1
        return text[pos:end], end
    return text[pos], pos + 1


def _read_bracket_group(text: str, pos: int) -> tuple[str | None, int]:
    """Read a balanced [...] optional argument starting at pos."""
    if pos >= len(text) or text[pos] != "[" or _is_escaped(text, pos):
        return None, pos
    depth = 0
    brace_depth = 0
    i = pos
    n = len(text)
    while i < n:
        ch = text[i]
        if not _is_escaped(text, i):
            if ch == "{":
                brace_depth += 1
            elif ch == "}" and brace_depth > 0:
                brace_depth -= 1
            elif brace_depth == 0:
                if ch == "[":
                    depth += 1
                elif ch == "]":
                    depth -= 1
                    if depth == 0:
                        return text[pos + 1 : i], i + 1
        i += 1
    return None, pos


def _read_brace_group(text: str, pos: int) -> tuple[str | None, int]:
    """Read a balanced {...} group starting at pos."""
    if pos >= len(text) or text[pos] != "{" or _is_escaped(text, pos):
        return None, pos
    depth = 0
    i = pos
    n = len(text)
    while i < n:
        ch = text[i]
        if not _is_escaped(text, i):
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
                if depth == 0:
                    return text[pos + 1 : i], i + 1
        i += 1
    return None, pos


def _skip_optional_brackets(text: str, pos: int) -> int:
    """Skip zero or more consecutive [...] optional argument groups."""
    while True:
        next_pos = _skip_ws(text, pos, allow_newline=True)
        inner, end_pos = _read_bracket_group(text, next_pos)
        if inner is None:
            return pos
        pos = end_pos


_PLACEHOLDER_AT_RE = re.compile(r"\x00TXT\d+\x00")


def _read_math_atom(text: str, pos: int) -> tuple[str | None, int]:
    """Read a single TeX math atom: {...}, placeholder, \\command, or single char."""
    pos = _skip_ws(text, pos, allow_newline=True)
    if pos >= len(text):
        return None, pos
    ph_match = _PLACEHOLDER_AT_RE.match(text, pos)
    if ph_match is not None:
        return ph_match.group(0), ph_match.end()
    if text[pos] == "{" and not _is_escaped(text, pos):
        return _read_brace_group(text, pos)
    if text[pos] == "\\":
        cmd, end_pos = _read_command_name(text, pos)
        if not cmd:
            return None, pos
        # If the atom is a unary wrapper like \hat{x}, \mathrm{T}, \text{max}, or \sqrt{x},
        # include its argument(s).
        if (
            cmd in _MATH_FONT_WRAPPERS
            or cmd in _MATH_TEXT_WRAPPERS
            or cmd in _MATH_ACCENT_WRAPPERS
            or cmd in ("sqrt", "norm", "abs")
        ):
            opt_end = _skip_optional_brackets(text, end_pos)
            arg_pos = _skip_ws(text, opt_end, allow_newline=True)
            inner, brace_end = _read_brace_group(text, arg_pos)
            if inner is not None:
                return text[pos:brace_end], brace_end
        if cmd in ("frac", "dfrac", "tfrac", "cfrac", "binom", "dbinom", "tbinom"):
            opt_end = _skip_optional_brackets(text, end_pos)
            _, cur2 = _read_math_atom(text, opt_end)
            if cur2 > opt_end:
                _, cur3 = _read_math_atom(text, cur2)
                if cur3 > cur2:
                    return text[pos:cur3], cur3
        return text[pos:end_pos], end_pos
    return text[pos], pos + 1


# ---------------------------------------------------------------------------
# Math-to-Speech Engine
# ---------------------------------------------------------------------------


def _format_superscript(sup_raw: str, text_store: list[str]) -> str:
    """Convert a superscript expression into spoken English."""
    cleaned = sup_raw.strip()
    if cleaned == "2":
        return " squared "
    if cleaned == "3":
        return " cubed "
    if cleaned in (r"\top", r"\intercal"):
        return " transpose "
    if cleaned in ("*", r"\ast", r"\star"):
        return " star "
    if cleaned in (r"\prime", "'"):
        return " prime "
    if cleaned == r"\circ":
        return " degrees "
    if cleaned == r"\dagger":
        return " dagger "
    spoken = _math_to_speech_inner(sup_raw, text_store).strip()
    if not spoken:
        return ""
    return f" to the power of {spoken} "


def _format_root(deg_raw: str | None, rad_raw: str, text_store: list[str]) -> str:
    """Convert \\sqrt[deg]{rad} into spoken English."""
    rad_spoken = _math_to_speech_inner(rad_raw, text_store).strip()
    if deg_raw is None or deg_raw.strip() in ("", "2"):
        return f" square root of {rad_spoken} "
    deg_clean = deg_raw.strip()
    if deg_clean == "3":
        return f" cube root of {rad_spoken} "
    deg_spoken = _math_to_speech_inner(deg_raw, text_store).strip()
    if re.fullmatch(r"[A-Za-z0-9]+", deg_spoken):
        return f" {deg_spoken}th root of {rad_spoken} "
    return f" root {deg_spoken} of {rad_spoken} "


def _convert_norm_delimiters(expr: str, text_store: list[str]) -> str:
    """Convert paired \\| ... \\| or \\lVert ... \\rVert and \\lvert ... \\rvert."""
    expr = re.sub(
        r"\\lVert\s*(.+?)\s*\\rVert",
        lambda m: f" norm of {_math_to_speech_inner(m.group(1), text_store).strip()} ",
        expr,
    )
    expr = re.sub(
        r"\\lvert\s*(.+?)\s*\\rvert",
        lambda m: f" absolute value of {_math_to_speech_inner(m.group(1), text_store).strip()} ",
        expr,
    )
    expr = re.sub(
        r"\\\|\s*(.+?)\s*\\\|",
        lambda m: f" norm of {_math_to_speech_inner(m.group(1), text_store).strip()} ",
        expr,
    )
    return expr


def _math_to_speech_inner(math_expr: str, text_store: list[str]) -> str:
    """Recursively convert a LaTeX math expression into TTS-friendly text."""
    s = math_expr

    # Normalize \arg\max and \arg\min before command scanning.
    s = re.sub(r"\\arg\s*\\max(?![A-Za-z])", r"\\argmax", s)
    s = re.sub(r"\\arg\s*\\min(?![A-Za-z])", r"\\argmin", s)

    # Handle multiline equation alignment markers (& and \\).
    s = re.sub(
        r"\\\\\s*&\s*(?=[=<>]|\\(?:leq?|geq?|neq?|approx|equiv|sim|propto|to|rightarrow))",
        " ",
        s,
    )
    s = s.replace(r"\\", ", ")
    s = re.sub(r"(?<!\\)&", " ", s)

    # Convert paired norm / abs delimiters before recursive command pass.
    s = _convert_norm_delimiters(s, text_store)

    # Pass 1: Scan commands with structured arguments (\frac, \sqrt, \text, wrappers, big ops).
    out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch == "\\":
            cmd, end_pos = _read_command_name(s, i)
            if not cmd:
                i = end_pos
                continue

            # Math spacing escapes: \, \; \: \> \  \!
            if cmd in (",", ";", ":", ">", " "):
                out.append(" ")
                i = end_pos
                continue
            if cmd == "!":
                i = end_pos
                continue
            if cmd in ("{", "}"):
                out.append(cmd)
                i = end_pos
                continue
            if cmd in ("%", "$", "#"):
                out.append(cmd)
                i = end_pos
                continue
            if cmd == "_":
                idx = len(text_store)
                text_store.append("_")
                out.append(f"\x00TXT{idx}\x00")
                i = end_pos
                continue

            if cmd in ("quad", "qquad", "enspace", "thinspace", "medspace", "thickspace"):
                out.append(" ")
                i = end_pos
                continue

            if cmd in _MATH_SIZING_NOOPS:
                # Some sizing macros can precede a delimiter directly, e.g. \left( or \Big|.
                out.append(" ")
                i = end_pos
                continue

            if cmd in ("label", "tag"):
                cur = end_pos
                if cur < n and s[cur] == "*":
                    cur += 1
                cur = _skip_ws(s, cur)
                _, arg_end = _read_brace_group(s, cur)
                i = arg_end if arg_end > cur else end_pos
                continue

            # Text blocks inside math: protect prose (including hyphens) from math operator rules.
            if cmd in _MATH_TEXT_WRAPPERS:
                cur = _skip_ws(s, end_pos)
                inner, arg_end = _read_brace_group(s, cur)
                if inner is not None:
                    cleaned_inner = _clean_prose_inline(inner).strip()
                    idx = len(text_store)
                    text_store.append(cleaned_inner)
                    out.append(f" \x00TXT{idx}\x00 ")
                    i = arg_end
                    continue

            # Fractions: \frac{a}{b}, \dfrac{a}{b}, \tfrac{a}{b}, \cfrac{a}{b}
            if cmd in ("frac", "dfrac", "tfrac", "cfrac"):
                cur = _skip_optional_brackets(s, end_pos)
                num, cur2 = _read_math_atom(s, cur)
                if num is not None:
                    den, cur3 = _read_math_atom(s, cur2)
                    if den is not None:
                        num_sp = _math_to_speech_inner(num, text_store).strip()
                        den_sp = _math_to_speech_inner(den, text_store).strip()
                        out.append(f" {num_sp} over {den_sp} ")
                        i = cur3
                        continue

            # Binomials: \binom{n}{k}
            if cmd in ("binom", "dbinom", "tbinom"):
                top_arg, cur2 = _read_math_atom(s, end_pos)
                if top_arg is not None:
                    bot_arg, cur3 = _read_math_atom(s, cur2)
                    if bot_arg is not None:
                        top_sp = _math_to_speech_inner(top_arg, text_store).strip()
                        bot_sp = _math_to_speech_inner(bot_arg, text_store).strip()
                        out.append(f" {top_sp} choose {bot_sp} ")
                        i = cur3
                        continue

            # Roots: \sqrt{x} or \sqrt[n]{x}
            if cmd == "sqrt":
                cur = _skip_ws(s, end_pos)
                deg, cur = _read_bracket_group(s, cur)
                rad, cur2 = _read_math_atom(s, cur)
                if rad is not None:
                    out.append(_format_root(deg, rad, text_store))
                    i = cur2
                    continue

            # Norm / abs convenience macros if defined in paper (\norm{x}, \abs{x})
            if cmd in ("norm", "abs"):
                cur = _skip_optional_brackets(s, end_pos)
                arg, cur2 = _read_math_atom(s, cur)
                if arg is not None:
                    arg_sp = _math_to_speech_inner(arg, text_store).strip()
                    label = "norm" if cmd == "norm" else "absolute value"
                    out.append(f" {label} of {arg_sp} ")
                    i = cur2
                    continue

            # Math accents (\hat{x}, \bar{x}, \tilde{x}, \vec{x}, \dot{x}, ...)
            if cmd in _MATH_ACCENT_WRAPPERS:
                arg, cur2 = _read_math_atom(s, end_pos)
                if arg is not None:
                    prefix, suffix = _MATH_ACCENT_WRAPPERS[cmd]
                    arg_sp = _math_to_speech_inner(arg, text_store).strip()
                    out.append(f" {prefix}{arg_sp}{suffix} ")
                    i = cur2
                    continue

            # Font/operator wrappers (\mathcal{L}, \mathbb{R}, \operatorname{softmax}, ...)
            if cmd in _MATH_FONT_WRAPPERS:
                cur = end_pos
                if cmd == "operatorname" and cur < n and s[cur] == "*":
                    cur += 1
                arg, cur2 = _read_math_atom(s, cur)
                if arg is not None:
                    arg_sp = _math_to_speech_inner(arg, text_store).strip()
                    out.append(f" {arg_sp} ")
                    i = cur2
                    continue

            # Big operators (\sum, \prod, \int, \lim, \argmax, ...) with optional bounds
            if cmd in _BIG_OPERATORS:
                op_word = _BIG_OPERATORS[cmd]
                cur = end_pos
                sub_arg: str | None = None
                sup_arg: str | None = None
                for _ in range(3):
                    nxt = _skip_ws(s, cur)
                    if nxt < n and s[nxt] == "\\":
                        maybe_lim, lim_end = _read_command_name(s, nxt)
                        if maybe_lim in ("limits", "nolimits"):
                            cur = lim_end
                            continue
                    if nxt < n and s[nxt] == "_" and sub_arg is None:
                        sub_arg, cur = _read_math_atom(s, nxt + 1)
                    elif nxt < n and s[nxt] == "^" and sup_arg is None:
                        sup_arg, cur = _read_math_atom(s, nxt + 1)
                    else:
                        break

                if cmd in ("lim", "limsup", "liminf") and sub_arg is not None:
                    sub_lim = re.sub(
                        r"\\(?:to|rightarrow|longrightarrow)(?![A-Za-z])",
                        " approaches ",
                        sub_arg,
                    )
                    sub_sp = _math_to_speech_inner(sub_lim, text_store).strip()
                    out.append(f" {op_word} as {sub_sp} ")
                elif sub_arg is not None and sup_arg is not None:
                    sub_sp = _math_to_speech_inner(sub_arg, text_store).strip()
                    sup_sp = _math_to_speech_inner(sup_arg, text_store).strip()
                    out.append(f" {op_word} from {sub_sp} to {sup_sp} ")
                elif sub_arg is not None:
                    sub_sp = _math_to_speech_inner(sub_arg, text_store).strip()
                    out.append(f" {op_word} over {sub_sp} ")
                elif sup_arg is not None:
                    sup_sp = _math_to_speech_inner(sup_arg, text_store).strip()
                    out.append(f" {op_word} to {sup_sp} ")
                else:
                    out.append(f" {op_word} ")
                i = cur
                continue

            # Leave leaf symbol macros (\alpha, \top, \leq, ...) intact until after
            # Pass 2 parses _ and ^ atoms so N^\alpha and Q^\top stay whole atoms.
            out.append(s[i:end_pos])
            i = end_pos
            continue

        out.append(ch)
        i += 1

    s = "".join(out)

    # Pass 2: Subscripts (_) and superscripts (^) with balanced brace/atom operands.
    script_out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        ch = s[i]
        if ch in ("_", "^") and not _is_escaped(s, i):
            if ch == "^":
                sup_atom, cur = _read_math_atom(s, i + 1)
                if sup_atom is not None:
                    # Check if immediately followed by a subscript (e.g. x^2_i -> x sub i squared).
                    nxt = _skip_ws(s, cur)
                    if nxt < n and s[nxt] == "_":
                        sub_atom, cur2 = _read_math_atom(s, nxt + 1)
                        if sub_atom is not None:
                            sub_sp = _math_to_speech_inner(sub_atom, text_store).strip()
                            script_out.append(f" sub {sub_sp} ")
                            script_out.append(_format_superscript(sup_atom, text_store))
                            i = cur2
                            continue
                    script_out.append(_format_superscript(sup_atom, text_store))
                    i = cur
                    continue
            else:
                sub_atom, cur = _read_math_atom(s, i + 1)
                if sub_atom is not None:
                    sub_sp = _math_to_speech_inner(sub_atom, text_store).strip()
                    script_out.append(f" sub {sub_sp} ")
                    i = cur
                    continue
        elif ch == "{" and not _is_escaped(s, i):
            inner, cur = _read_brace_group(s, i)
            if inner is not None:
                script_out.append(_math_to_speech_inner(inner, text_store))
                i = cur
                continue
        script_out.append(ch)
        i += 1

    s = "".join(script_out)

    # Pass 3: Expand leaf Greek letters, math symbols, and remaining TeX commands.
    sym_out: list[str] = []
    i = 0
    n = len(s)
    while i < n:
        if s[i] == "\\":
            cmd, end_pos = _read_command_name(s, i)
            if not cmd:
                i = end_pos
                continue
            if cmd in _GREEK_MACROS:
                sym_out.append(f" {_GREEK_MACROS[cmd]} ")
            elif cmd in _MATH_SYMBOLS:
                sym_out.append(f" {_MATH_SYMBOLS[cmd]} ")
            elif cmd.isalpha():
                sym_out.append(f" {cmd} ")
            else:
                sym_out.append(cmd)
            i = end_pos
            continue
        sym_out.append(s[i])
        i += 1

    s = "".join(sym_out)

    # Pass 4: Unicode Greek, superscript digits, primes, and ASCII math operators.
    for uni_char, word in _UNICODE_GREEK.items():
        if uni_char in s:
            s = s.replace(uni_char, f" {word} ")
    s = s.replace("²", " squared ").replace("³", " cubed ")
    s = s.replace("'''", " triple prime ").replace("''", " double prime ").replace("'", " prime ")
    s = s.replace("~", " ")

    s = s.replace(":=", " defined as ")
    s = s.replace("<=", " less than or equal to ")
    s = s.replace(">=", " greater than or equal to ")
    s = s.replace("!=", " not equal to ")
    s = s.replace("=", " equals ")
    s = s.replace("+", " plus ")
    s = s.replace("-", " minus ")
    s = s.replace("<", " less than ")
    s = s.replace(">", " greater than ")
    s = s.replace("/", " over ")

    # Normalize whitespace inside math expression.
    s = re.sub(r"\s+", " ", s).strip()
    s = re.sub(r"([(\[])\s+", r"\1", s)
    s = re.sub(r"\s+([)\],;:])", r"\1", s)
    s = re.sub(r"(?<!\.)\s+\.(?!\.)", ".", s)
    return s


def latex_math_to_speech(math_expr: str) -> str:
    """Convert a LaTeX math expression into clean spoken English for TTS."""
    if not isinstance(math_expr, str):
        raise TypeError("math_expr must be a string")
    text_store: list[str] = []
    converted = _math_to_speech_inner(math_expr, text_store)

    def _restore(match: re.Match[str]) -> str:
        return text_store[int(match.group(1))]

    restored = re.sub(r"\x00TXT(\d+)\x00", _restore, converted)
    restored = re.sub(r"\s+", " ", restored).strip()
    restored = re.sub(r"([(\[])\s+", r"\1", restored)
    restored = re.sub(r"\s+([)\],;:])", r"\1", restored)
    restored = re.sub(r"(?<!\.)\s+\.(?!\.)", ".", restored)
    return restored


# ---------------------------------------------------------------------------
# Document Structure & Prose Cleaning Stages
# ---------------------------------------------------------------------------


def _strip_comments(text: str) -> str:
    """Strip unescaped % LaTeX comments while preserving escaped \\%."""
    out_lines: list[str] = []
    for line in text.split("\n"):
        comment_idx: int | None = None
        for idx, ch in enumerate(line):
            if ch == "%" and not _is_escaped(line, idx):
                comment_idx = idx
                break
        if comment_idx is None:
            out_lines.append(line)
        else:
            prefix = line[:comment_idx]
            if prefix.strip() == "" and line.strip().startswith("%"):
                # Pure comment line: omit completely so comment blocks don't leave blank gaps.
                continue
            out_lines.append(prefix.rstrip())
    return "\n".join(out_lines)


def _extract_document_body(text: str) -> str:
    """Extract body within \\begin{document}...\\end{document}, keeping any preamble \\title."""
    begin_match = re.search(r"\\begin\s*\{\s*document\s*\}", text)
    if begin_match is None:
        return text

    preamble = text[: begin_match.start()]
    body = text[begin_match.end() :]
    end_match = re.search(r"\\end\s*\{\s*document\s*\}", body)
    if end_match is not None:
        body = body[: end_match.start()]

    # Preserve \title{...} if it was declared in the preamble.
    title_text = _find_command_arg(preamble, "title")
    if title_text is not None and not re.search(r"\\title(?![A-Za-z])", body):
        body = re.sub(r"\\maketitle(?![A-Za-z])", "", body)
        body = f"\\title{{{title_text}}}\n\n{body}"
    return body


def _find_command_arg(text: str, target_cmd: str) -> str | None:
    """Find the first brace argument of \\target_cmd[...]{...} in text."""
    pattern = re.compile(rf"\\{re.escape(target_cmd)}(?![A-Za-z])")
    match = pattern.search(text)
    if match is None or _is_escaped(text, match.start()):
        return None
    cur = match.end()
    if cur < len(text) and text[cur] == "*":
        cur += 1
    cur = _skip_optional_brackets(text, cur)
    cur = _skip_ws(text, cur)
    inner, _ = _read_brace_group(text, cur)
    return inner


def _strip_named_environments(text: str, env_names: frozenset[str]) -> str:
    """Strip \\begin{env}...\\end{env} blocks (with nesting and unclosed fallback)."""
    begin_re = re.compile(r"\\begin\s*\{\s*([A-Za-z0-9*]+)\s*\}")
    out: list[str] = []
    pos = 0
    n = len(text)

    while pos < n:
        match = begin_re.search(text, pos)
        if match is None:
            out.append(text[pos:])
            break
        env = match.group(1)
        if env not in env_names or _is_escaped(text, match.start()):
            out.append(text[pos : match.end()])
            pos = match.end()
            continue

        out.append(text[pos : match.start()])
        # Find matching \end{env}, accounting for nested \begin{env}.
        token_re = re.compile(
            rf"\\(begin|end)\s*\{{\s*{re.escape(env)}\s*\}}"
        )
        depth = 1
        scan_pos = match.end()
        end_idx = n
        while scan_pos < n and depth > 0:
            tok = token_re.search(text, scan_pos)
            if tok is None:
                end_idx = n
                break
            if not _is_escaped(text, tok.start()):
                if tok.group(1) == "begin":
                    depth += 1
                else:
                    depth -= 1
                    if depth == 0:
                        end_idx = tok.end()
                        break
            scan_pos = tok.end()

        out.append("\n\n")
        pos = end_idx

    return "".join(out)


def _convert_structural_environments(text: str) -> str:
    """Convert abstract, itemize/enumerate/description, and theorem-like environments."""
    # \begin{abstract} ... \end{abstract} -> ## Abstract
    text = re.sub(
        r"\\begin\s*\{\s*abstract\s*\}(.*?)\\end\s*\{\s*abstract\s*\}",
        lambda m: f"\n\n## Abstract\n\n{m.group(1).strip()}\n\n",
        text,
        flags=re.DOTALL,
    )

    # List environments: convert \item[...] and \item into Markdown bullets.
    list_env_re = re.compile(
        r"\\begin\s*\{\s*(itemize|enumerate|description)\s*\}(?:\[[^\]]*\])?(.*?)"
        r"\\end\s*\{\s*\1\s*\}",
        flags=re.DOTALL,
    )

    def _replace_list(match: re.Match[str]) -> str:
        body = match.group(2)
        return f"\n\n{_convert_items(body)}\n\n"

    prev = None
    while prev != text:
        prev = text
        text = list_env_re.sub(_replace_list, text)
    if r"\item" in text:
        text = _convert_items(text)

    # Theorem-like environments: preserve optional title and body prose.
    thm_names = "|".join(re.escape(k) for k in _THEOREM_ENVIRONMENTS)
    thm_re = re.compile(
        rf"\\begin\s*\{{\s*({thm_names})\s*\}}(.*?)"
        rf"\\end\s*\{{\s*\1\s*\}}",
        flags=re.DOTALL,
    )

    def _replace_thm(match: re.Match[str]) -> str:
        label = _THEOREM_ENVIRONMENTS[match.group(1)]
        rest = match.group(2)
        cur = _skip_ws(rest, 0)
        opt_title, after_opt = _read_bracket_group(rest, cur)
        if opt_title is not None:
            body = rest[after_opt:].strip()
            return f"\n\n{label} ({opt_title.strip()}): {body}\n\n"
        return f"\n\n{label}: {rest.strip()}\n\n"

    text = thm_re.sub(_replace_thm, text)

    # Unwrap benign prose environments like quote, quotation, center, flushleft.
    text = re.sub(
        r"\\(?:begin|end)\s*\{\s*(?:quote|quotation|verse|center|flushleft|flushright|minipage)\s*\}"
        r"(?:\{[^{}]*\})*",
        "\n\n",
        text,
    )
    return text


def _convert_items(body: str) -> str:
    """Convert \\item[label] or \\item markers into '- ' bullet lines."""
    out: list[str] = []
    i = 0
    n = len(body)
    while i < n:
        if body[i] == "\\" and not _is_escaped(body, i):
            cmd, end_pos = _read_command_name(body, i)
            if cmd == "item":
                while out and out[-1] in (" ", "\t"):
                    out.pop()
                prefix_nl = "" if (out and out[-1] == "\n") else "\n"
                cur = _skip_ws(body, end_pos, allow_newline=False)
                opt_label, after_opt = _read_bracket_group(body, cur)
                if opt_label is not None and opt_label.strip():
                    cur2 = _skip_ws(body, after_opt, allow_newline=False)
                    out.append(f"{prefix_nl}- {opt_label.strip()}: ")
                    i = cur2
                    continue
                cur2 = _skip_ws(body, end_pos, allow_newline=False)
                out.append(f"{prefix_nl}- ")
                i = cur2
                continue
        out.append(body[i])
        i += 1
    return "".join(out)


def _strip_commands_and_convert_headings(text: str) -> str:
    """Strip citations, refs, footnotes, preamble macros, and format section headings."""
    out: list[str] = []
    i = 0
    n = len(text)

    while i < n:
        if text[i] == "\\" and not _is_escaped(text, i):
            cmd, end_pos = _read_command_name(text, i)

            # Citations: \cite*?[...][...]{...}
            if cmd in _CITE_COMMANDS:
                cur = end_pos
                if cur < n and text[cur] == "*":
                    cur += 1
                cur = _skip_optional_brackets(text, cur)
                cur = _skip_ws(text, cur)
                inner, brace_end = _read_brace_group(text, cur)
                if inner is not None:
                    i = brace_end
                    continue

            # Two-arg definition commands: \newcommand{\foo}[1][default]{bar}
            if cmd in _STRIP_TWO_ARG_COMMANDS:
                cur = end_pos
                if cur < n and text[cur] == "*":
                    cur += 1
                cur = _skip_ws(text, cur)
                # First arg may be {\foo} or bare \foo
                first_inner, cur2 = _read_brace_group(text, cur)
                if first_inner is not None:
                    cur = cur2
                elif cur < n and text[cur] == "\\":
                    _, cur = _read_command_name(text, cur)
                cur = _skip_optional_brackets(text, cur)
                cur = _skip_ws(text, cur)
                _, cur3 = _read_brace_group(text, cur)
                i = cur3 if cur3 > cur else cur
                continue

            # Single-arg metadata/reference/layout commands: \label{...}, \footnote{...}, ...
            if cmd in _STRIP_SINGLE_ARG_COMMANDS:
                cur = end_pos
                if cur < n and text[cur] == "*":
                    cur += 1
                cur = _skip_optional_brackets(text, cur)
                cur = _skip_ws(text, cur)
                inner, brace_end = _read_brace_group(text, cur)
                if inner is not None:
                    i = brace_end
                    continue

            # Section headings: \section*?[short]{Heading Text}
            if cmd in _SECTION_LEVELS:
                level = _SECTION_LEVELS[cmd]
                cur = end_pos
                if cur < n and text[cur] == "*":
                    cur += 1
                cur = _skip_optional_brackets(text, cur)
                cur = _skip_ws(text, cur)
                heading_raw, brace_end = _read_brace_group(text, cur)
                if heading_raw is not None:
                    cleaned_heading = clean_latex_for_tts(heading_raw)
                    cleaned_heading = re.sub(r"\s+", " ", cleaned_heading).strip()
                    if cleaned_heading:
                        hashes = "#" * level
                        out.append(f"\n\n{hashes} {cleaned_heading}\n\n")
                    i = brace_end
                    continue

        out.append(text[i])
        i += 1

    return "".join(out)


def _convert_math_regions(text: str) -> str:
    """Convert display and inline math regions (and bare math macros) to speech."""
    # 1. Named display math environments (\begin{equation}...\end{equation}, align, etc.)
    env_names = "|".join(re.escape(e) for e in _DISPLAY_MATH_ENVIRONMENTS)
    display_env_re = re.compile(
        rf"\\begin\s*\{{\s*({env_names})\s*\}}(.*?)\\end\s*\{{\s*\1\s*\}}",
        flags=re.DOTALL,
    )
    text = display_env_re.sub(
        lambda m: f" {latex_math_to_speech(m.group(2))} ",
        text,
    )

    # Inline \begin{math}...\end{math}
    text = re.sub(
        r"\\begin\s*\{\s*math\s*\}(.*?)\\end\s*\{\s*math\s*\}",
        lambda m: latex_math_to_speech(m.group(1)),
        text,
        flags=re.DOTALL,
    )

    # 2. Linear scan for $$...$$, \[...\], \(...\), and $...$ respecting backslash escapes.
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        # \[ ... \]
        if text.startswith(r"\[", i) and not _is_escaped(text, i):
            end = _find_unescaped_seq(text, r"\]", i + 2)
            if end != -1:
                spoken = latex_math_to_speech(text[i + 2 : end])
                out.append(f" {spoken} ")
                i = end + 2
                continue

        # \( ... \)
        if text.startswith(r"\(", i) and not _is_escaped(text, i):
            end = _find_unescaped_seq(text, r"\)", i + 2)
            if end != -1:
                out.append(latex_math_to_speech(text[i + 2 : end]))
                i = end + 2
                continue

        # $$ ... $$
        if text.startswith("$$", i) and not _is_escaped(text, i):
            end = _find_unescaped_seq(text, "$$", i + 2)
            if end != -1:
                spoken = latex_math_to_speech(text[i + 2 : end])
                out.append(f" {spoken} ")
                i = end + 2
                continue

        # $ ... $ (inline; do not cross blank paragraph breaks)
        if text[i] == "$" and not _is_escaped(text, i):
            end = _find_closing_inline_dollar(text, i + 1)
            if end != -1:
                out.append(latex_math_to_speech(text[i + 1 : end]))
                i = end + 1
                continue

        out.append(text[i])
        i += 1

    text = "".join(out)

    # 3. Handle bare math macros/superscripts appearing outside $...$ delimiters.
    text = _convert_stray_math_in_prose(text)
    return text


def _find_unescaped_seq(text: str, seq: str, start: int) -> int:
    """Find the next unescaped occurrence of seq starting at start, or -1."""
    pos = start
    while True:
        idx = text.find(seq, pos)
        if idx == -1:
            return -1
        if not _is_escaped(text, idx):
            return idx
        pos = idx + 1


def _find_closing_inline_dollar(text: str, start: int) -> int:
    """Find closing unescaped single '$' before any blank line."""
    i = start
    n = len(text)
    while i < n:
        if text[i] == "\n" and i + 1 < n and text[i + 1] == "\n":
            return -1
        if text[i] == "$" and not _is_escaped(text, i):
            if i + 1 < n and text[i + 1] == "$":
                return -1
            return i
        i += 1
    return -1


def _convert_stray_math_in_prose(text: str) -> str:
    """Convert unambiguous math macros (\\frac, \\sqrt, Greek, superscripts) outside $...$."""
    out: list[str] = []
    i = 0
    n = len(text)
    while i < n:
        if text[i] == "\\" and not _is_escaped(text, i):
            cmd, end_pos = _read_command_name(text, i)
            if cmd in ("frac", "dfrac", "tfrac", "cfrac"):
                cur = _skip_optional_brackets(text, end_pos)
                num, cur2 = _read_math_atom(text, cur)
                if num is not None:
                    den, cur3 = _read_math_atom(text, cur2)
                    if den is not None:
                        out.append(latex_math_to_speech(text[i:cur3]))
                        i = cur3
                        continue
            if cmd == "sqrt":
                cur = _skip_ws(text, end_pos)
                _, cur = _read_bracket_group(text, cur)
                rad, cur2 = _read_math_atom(text, cur)
                if rad is not None:
                    out.append(latex_math_to_speech(text[i:cur2]))
                    i = cur2
                    continue
            if cmd in _GREEK_MACROS:
                out.append(f" {_GREEK_MACROS[cmd]} ")
                i = end_pos
                continue
            if cmd in _MATH_SYMBOLS and cmd not in ("to", "in", "ni", "mid", "Re", "Im", "Pr"):
                out.append(f" {_MATH_SYMBOLS[cmd]} ")
                i = end_pos
                continue
            # Preserve LaTeX accent commands like \^{o} or \^o before superscript handling.
            if cmd in _ACCENT_COMBINING:
                out.append(text[i:end_pos])
                i = end_pos
                continue

        # Stray superscripts in prose/fragments, e.g. x^2, 10^{6}, R^n (not preceded by '\').
        if text[i] == "^" and i > 0 and not _is_escaped(text, i) and (
            text[i - 1].isalnum() or text[i - 1] in (")", "]")
        ):
            sup_atom, cur = _read_math_atom(text, i + 1)
            if sup_atom is not None:
                text_store: list[str] = []
                sup_spoken = _format_superscript(sup_atom, text_store)
                sup_spoken = re.sub(
                    r"\x00TXT(\d+)\x00",
                    lambda m: text_store[int(m.group(1))],
                    sup_spoken,
                )
                out.append(sup_spoken.rstrip())
                if cur < n and text[cur].isalnum():
                    out.append(" ")
                i = cur
                continue

        out.append(text[i])
        i += 1

    res = "".join(out)
    res = res.replace("²", " squared").replace("³", " cubed")
    return res


def _apply_latex_accents(text: str) -> str:
    """Convert common LaTeX diacritics (e.g. \\'e, \\\"{o}, \\c{c}) to Unicode NFC."""
    # Braced form: \' {e} or \c{c}
    def _replace_braced(match: re.Match[str]) -> str:
        acc = match.group(1)
        ch = match.group(2)
        return unicodedata.normalize("NFC", ch + _ACCENT_COMBINING[acc])

    text = re.sub(
        r"\\(['`^\"~=.uvHcr])\s*\{\s*([A-Za-z])\s*\}",
        _replace_braced,
        text,
    )

    # Shorthand form for punctuation accents: \'e, \"o, \~n, \^o, \`a
    text = re.sub(
        r"\\(['`^\"~=])([A-Za-z])",
        _replace_braced,
        text,
    )
    text = re.sub(r"\\i(?![A-Za-z])", "ı", text)
    return text


def _clean_prose_inline(text: str) -> str:
    """Unwrap prose formatting commands, accents, quotes, dashes, and escapes."""
    s = _apply_latex_accents(text)

    # Iteratively unwrap \href{url}{anchor}, \textbf{...}, {\bf ...}, etc.
    for _ in range(8):
        changed = False
        out: list[str] = []
        i = 0
        n = len(s)
        while i < n:
            if s[i] == "\\" and not _is_escaped(s, i):
                cmd, end_pos = _read_command_name(s, i)
                if cmd == "href":
                    cur = _skip_optional_brackets(s, end_pos)
                    cur = _skip_ws(s, cur)
                    url_arg, cur2 = _read_brace_group(s, cur)
                    if url_arg is not None:
                        cur2 = _skip_ws(s, cur2)
                        anchor, cur3 = _read_brace_group(s, cur2)
                        if anchor is not None:
                            out.append(anchor)
                            i = cur3
                            changed = True
                            continue
                if cmd in _PROSE_UNWRAP_COMMANDS:
                    cur = _skip_optional_brackets(s, end_pos)
                    cur = _skip_ws(s, cur)
                    inner, cur2 = _read_brace_group(s, cur)
                    if inner is not None:
                        out.append(inner)
                        i = cur2
                        changed = True
                        continue
                if cmd in _PROSE_NOOP_SWITCHES:
                    out.append(" ")
                    i = end_pos
                    changed = True
                    continue
            elif s[i] == "{" and not _is_escaped(s, i):
                inner, cur2 = _read_brace_group(s, i)
                if inner is not None:
                    # Strip leading legacy font switch inside group: {\bf text} -> text
                    inner_clean = re.sub(
                        r"^\s*\\(?:bf|it|rm|sc|tt|sl|em|bfseries|itshape|small|large|Large)\b\s*",
                        "",
                        inner,
                    )
                    out.append(inner_clean)
                    i = cur2
                    changed = True
                    continue
            out.append(s[i])
            i += 1
        s = "".join(out)
        if not changed:
            break

    # LaTeX line breaks and spacing escapes in prose
    s = re.sub(r"\\\\(?:\*?\s*\[[^\]]*\])?", " ", s)
    s = s.replace(r"\ ", " ").replace(r"\,", " ").replace(r"\;", " ").replace(r"\:", " ")
    s = s.replace(r"\!", "")

    # LaTeX escaped literal characters
    s = (
        s.replace(r"\%", "%")
        .replace(r"\$", "$")
        .replace(r"\&", "&")
        .replace(r"\#", "#")
        .replace(r"\_", "_")
        .replace(r"\{", "{")
        .replace(r"\}", "}")
        .replace(r"\textasciitilde", "~")
        .replace(r"\textbackslash", "\\")
    )

    # Quotes, dashes, and non-breaking spaces
    s = s.replace("``", '"').replace("''", '"')
    s = re.sub(r"`([^`'\n]+)'", r"'\1'", s)
    s = s.replace("---", "—").replace("--", "-")
    s = s.replace("~", " ")

    # Any leftover unknown zero-arg alphabetic command (\foo -> foo)
    s = re.sub(r"\\([A-Za-z]+)", r"\1", s)
    return s


def _finalize_whitespace(text: str) -> str:
    """Clean punctuation spacing, empty citation parens, and paragraph blank lines."""
    # Remove empty parentheses left behind by (\cite{...}) while keeping foo().
    text = re.sub(r"(?:(?<=^)|(?<=[\s(\[{]))\(\s*\)", "", text)
    text = re.sub(r"(?:(?<=^)|(?<=[\s(\[{]))\[\s*\]", "", text)

    cleaned_lines: list[str] = []
    for raw_line in text.split("\n"):
        line = re.sub(r"[ \t]+", " ", raw_line).strip()
        if not line:
            cleaned_lines.append("")
            continue
        # Remove spaces before punctuation and inside delimiters.
        line = re.sub(r"\s+([,.;:?!])", r"\1", line)
        line = re.sub(r"([(\[])\s+", r"\1", line)
        line = re.sub(r"\s+([)\]])", r"\1", line)
        line = re.sub(r"[ \t]+", " ", line).strip()
        cleaned_lines.append(line)

    joined = "\n".join(cleaned_lines)
    joined = re.sub(r"\n{3,}", "\n\n", joined)
    return joined.strip()


# ---------------------------------------------------------------------------
# Public Entry Point
# ---------------------------------------------------------------------------


def clean_latex_for_tts(latex_text: str) -> str:
    """Clean arXiv LaTeX source into readable, TTS-ready text with preserved headings.

    Converts inline and display math (e.g. ``\\frac{a}{b}`` -> ``a over b``,
    Greek symbols, superscripts/subscripts, roots, sums), strips non-spoken
    constructs such as ``\\cite{...}`` and ``\\begin{figure}...\\end{figure}``,
    and preserves readable Markdown section headings.
    """
    if not isinstance(latex_text, str):
        raise TypeError("latex_text must be a string")
    if not latex_text.strip():
        return ""

    text = latex_text.replace("\r\n", "\n").replace("\r", "\n")
    text = _strip_comments(text)
    text = _extract_document_body(text)
    text = _strip_named_environments(text, _STRIP_ENVIRONMENTS)
    text = _convert_structural_environments(text)
    text = _strip_commands_and_convert_headings(text)
    text = _convert_math_regions(text)
    text = _clean_prose_inline(text)
    return _finalize_whitespace(text)
