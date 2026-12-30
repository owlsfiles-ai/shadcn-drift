#!/usr/bin/env python3
"""shadcn/ui component-drift tool (local only, stdlib only).

Three-way, line-based comparison:
  baseline = the component as originally copied into the project
  local    = the project's current copy
  upstream = the current reference component

Classification is a HEURISTIC, not proof of intent:
  intentional_local   local changed, upstream did not (intent must be
                      confirmed by the code owner; it may be an accident)
  missed_upstream     upstream changed, local still equals baseline
                      (may be a fix, a feature, or a breaking change)
  conflict            both sides changed overlapping baseline lines
  converged           both sides made the identical change
  differs_unknown_origin  degraded two-way mode (no baseline): the copies
                      differ, but who changed what cannot be known

2026-12-25 user-value upgrade:
  * Formatting normalization before comparison (quote style, semicolons,
    trailing commas, Tailwind class order, line reflow, import order,
    blank lines) so a different Prettier config does not manufacture
    drift. Use --no-normalize to measure the raw noise.
  * Baseline inference when the original copy is unknown: nearest
    upstream candidate release, or the git-history version of the local
    file closest to upstream — always with source + confidence, and a
    refusal threshold. With no usable baseline, an honestly degraded
    two-way report instead of an invented classification.
  * Accessibility checks look at the whole opening tag (multi-line
    props, {...props} spreads) to avoid false alarms.
  * Directory mode for a whole components folder, and an
    "action first" ordering (missed upstream fixes / conflicts / a11y).

No network, no dependencies, no auto-merge. Proposed patches are
reviewable diffs, never applied automatically.
"""
from __future__ import annotations

import argparse
import difflib
import json
import re
import subprocess
import sys
from dataclasses import asdict, dataclass
from pathlib import Path


@dataclass
class Change:
    kind: str
    baseline_start: int  # 1-based, inclusive; may be empty range for inserts
    baseline_end: int
    baseline_lines: list[str]
    local_lines: list[str]
    upstream_lines: list[str]
    note: str


@dataclass
class A11yFinding:
    rule: str
    line: int
    snippet: str
    message: str
    patch_hint: str


# --- Formatting normalization ------------------------------------------------
# Comparison-only: originals are kept for display. Known masking risks,
# accepted and documented: spacing inside a text string, a trailing comma
# vs none, and class-token order inside class-like strings (CSS class
# order in the attribute does not decide specificity; stylesheet order does).

_CLASS_WORDS = {
    "flex", "grid", "block", "hidden", "border", "rounded", "shadow",
    "relative", "absolute", "fixed", "sticky", "truncate", "uppercase",
    "lowercase", "capitalize", "italic", "underline", "container",
    "sr-only", "not-sr-only", "visible", "invisible", "static",
}
_TOKEN_OK = re.compile(r"^[A-Za-z0-9_\-:\/\[\].%()#@!&*=,]+$")
_QUOTED = re.compile(r'"[^"\n]*"|\'[^\'\n]*\'|`[^`\n]*`')


def _is_class_string(content: str) -> bool:
    tokens = content.split()
    if len(tokens) < 2 or not all(_TOKEN_OK.match(t) for t in tokens):
        return False
    return any(("-" in t or ":" in t or "/" in t or t in _CLASS_WORDS)
               for t in tokens)


def _normalize_quoted(match: re.Match) -> str:
    raw = match.group(0)
    content = raw[1:-1]
    if "${" in content or '"' in content:
        return raw  # template expression / embedded quote: leave alone
    if _is_class_string(content):
        content = " ".join(sorted(content.split()))
    return '"' + content + '"'


def normalize_line(line: str) -> str:
    s = line.strip()
    parts, last = [], 0
    for m in _QUOTED.finditer(s):
        parts.append(re.sub(r"\s+", " ", s[last:m.start()]))
        parts.append(_normalize_quoted(m))
        last = m.end()
    parts.append(re.sub(r"\s+", " ", s[last:]))
    s = "".join(parts).strip()
    if s.endswith(";"):
        s = s[:-1].rstrip()
    if s.endswith(","):
        s = s[:-1].rstrip()
    return s


def normalize_lines(lines: list[str]) -> list[str]:
    return [normalize_line(l) for l in lines]


_TOKEN = re.compile(r'"[^"]*"|[A-Za-z_$][\w$]*|\d+\.?\d*|\S')


def _canonical_tokens(lines: list[str]) -> list[str]:
    # Commas/semicolons are formatting (trailing commas, semi style),
    # never meaning, in the reflow comparison.
    return [t for t in _TOKEN.findall("\n".join(normalize_lines(lines)))
            if t not in (",", ";")]


_STRING_ONLY = re.compile(r'^["\'`].*["\'`],?$')


def _is_format_only(a_lines: list[str], b_lines: list[str]) -> bool:
    """True when two ranges differ only by formatting/reflow/order of
    imports or class-string entries — not by code meaning."""
    a_norm = [l for l in normalize_lines(a_lines) if l]
    b_norm = [l for l in normalize_lines(b_lines) if l]
    if not a_norm and not b_norm:
        return True  # blank lines only
    if _canonical_tokens(a_lines) == _canonical_tokens(b_lines):
        return True  # reflow / indent / quote / class order
    if sorted(a_norm) == sorted(b_norm) and all(
            l.startswith("import ") or _STRING_ONLY.match(l)
            for l in a_norm + b_norm):
        return True  # import sorting / class-entry permutation
    return False


def _comparison_view(lines: list[str]) -> tuple[list[str], list[int]]:
    """Normalized non-blank lines + map back to original indices.

    Blank lines vanish (Prettier blank-line noise), and consecutive
    import lines are sorted (organize-imports). Display ranges are
    mapped back to original line numbers; a range inside a sorted
    import run may display a neighbouring import line too.
    """
    pairs = [(normalize_line(l), i) for i, l in enumerate(lines)]
    pairs = [(l, i) for l, i in pairs if l]
    out: list[tuple[str, int]] = []
    run: list[tuple[str, int]] = []

    def flush():
        out.extend(sorted(run))
        run.clear()

    for pair in pairs:
        if pair[0].startswith("import "):
            run.append(pair)
        else:
            flush()
            out.append(pair)
    flush()
    return [l for l, _ in out], [i for _, i in out]


def _changed_blocks(baseline: list[str], other: list[str],
                    normalize: bool = True):
    """Non-equal opcodes as (i1, i2, j1, j2) baseline/other ranges
    in ORIGINAL line indices.

    Equal-length replacements are refined to single lines, so adjacent
    independent edits classify separately. With normalization on, blocks
    that differ only by formatting are dropped entirely.
    """
    if normalize:
        a, a_map = _comparison_view(baseline)
        b, b_map = _comparison_view(other)
    else:
        a, a_map = baseline, list(range(len(baseline)))
        b, b_map = other, list(range(len(other)))

    def orig(mapping: list[int], total: int, lo: int, hi: int):
        start = mapping[lo] if lo < len(mapping) else total
        end = mapping[hi - 1] + 1 if hi > lo else start
        return start, end

    sm = difflib.SequenceMatcher(a=a, b=b, autojunk=False)
    blocks = []
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            continue
        if i2 - i1 == j2 - j1 and i2 - i1 > 1:
            spans = [(i1 + k, i1 + k + 1, j1 + k, j1 + k + 1)
                     for k in range(i2 - i1)]
        else:
            spans = [(i1, i2, j1, j2)]
        for s1, s2, t1, t2 in spans:
            o1, o2 = orig(a_map, len(baseline), s1, s2)
            p1, p2 = orig(b_map, len(other), t1, t2)
            blocks.append((o1, o2, p1, p2))
    if normalize:
        blocks = [blk for blk in blocks
                   if not _is_format_only(baseline[blk[0]:blk[1]],
                                          other[blk[2]:blk[3]])]
        # A moved line (import sorting) surfaces as a separate delete +
        # insert pair; cancel pairs whose normalized lines match and are
        # all imports or class-string entries.
        def movable(lines: list[str]) -> list[str] | None:
            norm = [l for l in normalize_lines(lines) if l]
            if norm and all(l.startswith("import ")
                            or _STRING_ONLY.match(l) for l in norm):
                return sorted(norm)
            return None

        cancelled: set[int] = set()
        for i, blk in enumerate(blocks):
            if i in cancelled or blk[2] != blk[3]:
                continue  # only pure deletions pair up
            deleted = movable(baseline[blk[0]:blk[1]])
            if deleted is None:
                continue
            for j, other_blk in enumerate(blocks):
                if (j == i or j in cancelled
                        or other_blk[0] != other_blk[1]):
                    continue  # only pure insertions
                if movable(other[other_blk[2]:other_blk[3]]) == deleted:
                    cancelled.update((i, j))
                    break
        blocks = [blk for i, blk in enumerate(blocks) if i not in cancelled]
    return blocks


def _overlaps(a, b) -> bool:
    """Overlap of baseline ranges; two inserts at the same point overlap."""
    a1, a2, b1, b2 = a[0], a[1], b[0], b[1]
    if a1 == a2 and b1 == b2:      # both pure insertions
        return a1 == b1
    if a1 == a2:                    # a inserts inside/at edge of b's range
        return b1 <= a1 <= b2
    if b1 == b2:
        return a1 <= b1 <= a2
    return a1 < b2 and b1 < a2


NOTES = {
    "intentional_local": "تغيّر محلي فقط — يُرجَّح أنه مقصود، ولا يثبت القصد؛ يؤكده مالك الكود.",
    "missed_upstream": "تغيّر الأصل وبقي المحلي كالأساس — تغيير فائت؛ قد يكون إصلاحًا أو ميزة أو كسرًا، يراجَع يدويًا.",
    "conflict": "غيّر الطرفان الأسطر نفسها بصورة مختلفة — دمج يدوي لازم، لا أتمتة.",
    "converged": "غيّر الطرفان بالصورة نفسها — لا إجراء.",
    "differs_unknown_origin": "يختلف المحلي عن الأصل ولا أساس معروفًا — لا يمكن معرفة من غيّر: تعديل محلي مقصود أم إصلاح فائت؟ يلزم أساس للتمييز.",
}


def classify(baseline: list[str], local: list[str],
             upstream: list[str], normalize: bool = True) -> list[Change]:
    """Classify changed blocks, grouping blocks that overlap.

    Overlapping local/upstream blocks form one region (connected
    component), however many blocks each side contributed. A region
    touched by both sides is "converged" only when both sides' RESULT
    over the region's whole baseline span is identical -- comparing
    just the changed lines called it converged when upstream had also
    deleted an adjacent line local kept (a false clean hiding a missed
    deletion), and greedy one-to-one matching double-counted one
    region as conflict + missed_upstream.
    """
    local_blocks = _changed_blocks(baseline, local, normalize)
    upstream_blocks = _changed_blocks(baseline, upstream, normalize)
    tagged = [("local", blk) for blk in local_blocks] + \
             [("upstream", blk) for blk in upstream_blocks]

    parent = list(range(len(tagged)))

    def find(i: int) -> int:
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i

    for i in range(len(tagged)):
        for j in range(i + 1, len(tagged)):
            if tagged[i][0] != tagged[j][0] and _overlaps(
                    tagged[i][1], tagged[j][1]):
                parent[find(i)] = find(j)

    regions: dict[int, list[tuple[str, tuple]]] = {}
    for i, item in enumerate(tagged):
        regions.setdefault(find(i), []).append(item)

    def segment(blocks: list[tuple], other: list[str],
                span_lo: int, span_hi: int) -> list[str]:
        """One side's resulting lines over baseline[span_lo:span_hi]:
        its changed lines, with untouched baseline lines in between."""
        out: list[str] = []
        cursor = span_lo
        for b1, b2, o1, o2 in sorted(blocks):
            out.extend(baseline[cursor:max(cursor, b1)])
            out.extend(other[o1:o2])
            cursor = max(cursor, b2)
        out.extend(baseline[cursor:span_hi])
        return out

    def comparable(lines: list[str]) -> list[str]:
        if normalize:
            return [l for l in normalize_lines(lines) if l]
        return lines

    changes: list[Change] = []
    for region in regions.values():
        lbs = [blk for side, blk in region if side == "local"]
        ubs = [blk for side, blk in region if side == "upstream"]
        if not ubs:
            for lb in lbs:
                changes.append(Change(
                    "intentional_local", lb[0] + 1, lb[1],
                    baseline[lb[0]:lb[1]], local[lb[2]:lb[3]], [],
                    NOTES["intentional_local"]))
        elif not lbs:
            for ub in ubs:
                changes.append(Change(
                    "missed_upstream", ub[0] + 1, ub[1],
                    baseline[ub[0]:ub[1]], [], upstream[ub[2]:ub[3]],
                    NOTES["missed_upstream"]))
        else:
            span_lo = min(blk[0] for _, blk in region)
            span_hi = max(blk[1] for _, blk in region)
            local_seg = segment(lbs, local, span_lo, span_hi)
            upstream_seg = segment(ubs, upstream, span_lo, span_hi)
            kind = ("converged"
                    if comparable(local_seg) == comparable(upstream_seg)
                    else "conflict")
            changes.append(Change(
                kind, span_lo + 1, span_hi, baseline[span_lo:span_hi],
                local_seg, upstream_seg, NOTES[kind]))

    return sorted(changes, key=lambda c: (c.baseline_start, c.kind))


# --- Baseline inference ------------------------------------------------------

def similarity(a: list[str], b: list[str]) -> float:
    """Normalized-line similarity ratio in [0, 1]."""
    return difflib.SequenceMatcher(
        a=_comparison_view(a)[0], b=_comparison_view(b)[0],
        autojunk=False).ratio()


def _confidence(sim: float, margin: float) -> str:
    if sim >= 0.95 and margin >= 0.02:
        return "high"
    if sim >= 0.88:
        return "medium"
    return "low"


def infer_baseline_from_candidates(local: list[str],
                                   candidates: dict[str, list[str]],
                                   threshold: float = 0.80) -> dict:
    """Pick the candidate upstream release closest to the local copy.

    Refuses (accepted=False) below `threshold`: a wrong baseline is worse
    than an honest two-way report, because it invents classifications.
    """
    scored = sorted(((similarity(local, lines), name)
                     for name, lines in candidates.items()), reverse=True)
    if not scored:
        return {"accepted": False, "source": "candidates",
                "detail": "لا مرشحين."}
    best_sim, best_name = scored[0]
    second_sim = scored[1][0] if len(scored) > 1 else 0.0
    margin = best_sim - second_sim
    if best_sim < threshold:
        return {"accepted": False, "source": "candidates",
                "best_candidate": best_name,
                "similarity": round(best_sim, 4),
                "detail": (f"أقرب مرشح ({best_name}) تشابهه "
                           f"{best_sim:.2f} دون عتبة {threshold:.2f} — "
                           "رُفض الاستنتاج حتى لا يُختلق تصنيف.")}
    return {"accepted": True, "source": "candidates",
            "candidate": best_name, "lines": candidates[best_name],
            "similarity": round(best_sim, 4), "margin": round(margin, 4),
            "confidence": _confidence(best_sim, margin),
            "detail": (f"الأساس مستنتج: أقرب إصدار أصل مرشح هو "
                       f"{best_name} (تشابه {best_sim:.2f}، هامش عن "
                       f"التالي {margin:.2f}). تعديلات محلية سبقت هذا "
                       "الإصدار أو لحقته قد تُصنّف خطأً؛ راجع الثقة.")}


def infer_baseline_from_git(local_path: str | Path,
                            upstream: list[str],
                            max_commits: int = 60) -> dict:
    """Pick the historical version of the local file closest to upstream.

    Rationale: if the project ever synced with upstream (initial copy or
    a later update), that version is near-pristine and closest to the
    current upstream. If the file was customized in its very first
    commit and never synced, the closest version still contains those
    tweaks — similarity/confidence expose that instead of hiding it.
    Renames are followed for the commit list; content is read at the
    current path, so a renamed file may yield fewer versions.
    """
    path = Path(local_path).resolve()

    def git(*args: str) -> subprocess.CompletedProcess:
        return subprocess.run(["git", "-C", str(path.parent), *args],
                              capture_output=True, text=True, timeout=30)

    top = git("rev-parse", "--show-toplevel")
    if top.returncode != 0:
        return {"accepted": False, "source": "git",
                "detail": "الملف المحلي ليس داخل مستودع git."}
    rel = str(path.relative_to(Path(top.stdout.strip()).resolve()))
    log = git("log", "--follow", f"--max-count={max_commits}",
              "--format=%H%x09%ad%x09%s", "--date=short", "--", rel)
    commits = [l.split("\t", 2) for l in log.stdout.splitlines() if "\t" in l]
    if not commits:
        return {"accepted": False, "source": "git",
                "detail": "لا تاريخ git لهذا الملف (غير مُتتبَّع؟)."}
    versions = []
    for commit, date, subject in commits:
        show = git("show", f"{commit}:{rel}")
        if show.returncode == 0:
            lines = show.stdout.splitlines()
            versions.append((similarity(lines, upstream), commit, date,
                             subject, lines))
    if not versions:
        return {"accepted": False, "source": "git",
                "detail": "تعذّرت قراءة أي نسخة تاريخية (أعيدت تسمية الملف؟)."}
    versions.sort(key=lambda v: v[0], reverse=True)
    best_sim, commit, date, subject, lines = versions[0]
    # Oldest scanned version, for the report's context.
    oldest = min(versions, key=lambda v: v[2])
    margin = best_sim - (versions[1][0] if len(versions) > 1 else 0.0)
    if best_sim < 0.80:
        return {"accepted": False, "source": "git",
                "similarity": round(best_sim, 4),
                "versions_scanned": len(versions),
                "detail": (f"أقرب نسخة تاريخية إلى الأصل تشابهها "
                           f"{best_sim:.2f} دون عتبة 0.80 — رُفض "
                           "الاستنتاج؛ المكوّن ربما أعيدت كتابته محليًا.")}
    return {"accepted": True, "source": "git", "lines": lines,
            "commit": commit[:12], "date": date, "subject": subject,
            "similarity": round(best_sim, 4),
            "versions_scanned": len(versions),
            "oldest_version_similarity": round(oldest[0], 4),
            "confidence": _confidence(best_sim, margin),
            "detail": (f"الأساس مستنتج من git: نسخة {date} "
                       f"({commit[:12]} «{subject}») هي الأقرب إلى الأصل "
                       f"(تشابه {best_sim:.2f} من {len(versions)} نسخة). "
                       "إن عُدّل المكوّن في أول commit ولم يُزامَن قط، "
                       "فتلك التعديلات داخل هذا الأساس ولن تظهر محلية.")}


# --- Accessibility static checks (local copy) -------------------------------

def _tag_window(lines: list[str], start: int, bound: int = 15) -> str:
    """Opening-tag text from 0-based `start` until its closing '>'."""
    out = []
    for line in lines[start:start + bound]:
        out.append(line)
        stripped = line.strip()
        if stripped.endswith("/>") or (stripped.endswith(">")
                                       and not stripped.endswith("=>")):
            break
    return "\n".join(out)


def _class_context(lines: list[str], i: int) -> str:
    """Lines of the className expression around 0-based i (array entries)."""
    def is_class_line(s: str) -> bool:
        return bool(_STRING_ONLY.match(s.strip())
                    or "className" in s or "cn(" in s or "clsx(" in s)
    lo = i
    while lo > 0 and is_class_line(lines[lo - 1]):
        lo -= 1
    hi = i
    while hi + 1 < len(lines) and is_class_line(lines[hi + 1]):
        hi += 1
    return "\n".join(lines[lo:hi + 1])


def check_a11y(lines: list[str]) -> list[A11yFinding]:
    findings: list[A11yFinding] = []
    for n, line in enumerate(lines, start=1):
        stripped = line.strip()
        # A11Y001: icon-only button without an accessible name.
        if "<button" in line:
            tag = _tag_window(lines, n - 1)
            window_lines = []
            for follow in lines[n - 1:n + 25]:
                window_lines.append(follow)
                if "</button>" in follow:
                    break
            window = "\n".join(window_lines)
            has_icon = bool(re.search(r"<(svg|Icon|[A-Z]\w*Icon)\b", window))
            has_text = bool(re.search(r">\s*[A-Za-z\u0600-\u06FF][^<{]*<",
                                      window))
            named = ("aria-label" in tag or "aria-labelledby" in tag
                     or "{..." in tag)  # spread may carry the name: unknown
            if has_icon and not has_text and not named:
                findings.append(A11yFinding(
                    "A11Y001", n, stripped,
                    "زر أيقونة بلا اسم وصولي (aria-label/aria-labelledby).",
                    'أضف aria-label بصياغة بشرية تصف الفعل، لا نصًا مولّدًا.'))
        # A11Y002: outline removed with no visible focus replacement
        # anywhere in the same className expression.
        if "outline-none" in line:
            ctx = _class_context(lines, n - 1)
            if "focus-visible:" not in ctx and "focus:" not in ctx:
                findings.append(A11yFinding(
                    "A11Y002", n, stripped,
                    "outline-none بلا بديل تركيز مرئي في تعبير className نفسه.",
                    "أضف focus-visible:ring-2 (أو ما يعادلها في نظام المشروع)."))
        # A11Y003: img without alt in its opening tag.
        if re.search(r"<img\b", line):
            tag = _tag_window(lines, n - 1)
            if "alt=" not in tag and "{..." not in tag:
                findings.append(A11yFinding(
                    "A11Y003", n, stripped, "img بلا alt.",
                    'أضف alt وصفيًا، أو alt="" إن كانت زخرفية فعلًا.'))
        # A11Y004: clickable div/span without keyboard semantics.
        if re.search(r"<(div|span)\b", line) and "onClick" in _tag_window(lines, n - 1):
            tag = _tag_window(lines, n - 1)
            if "role=" not in tag and "tabIndex" not in tag:
                findings.append(A11yFinding(
                    "A11Y004", n, stripped,
                    "عنصر div/span قابل للنقر بلا role/tabIndex — غير قابل للوصول بلوحة المفاتيح.",
                    "استبدله بـ <button> أصلًا؛ role+tabIndex حل أخير."))
        # A11Y005: input with neither aria-label nor id in its opening tag.
        if re.search(r"<input\b", line):
            tag = _tag_window(lines, n - 1)
            if ("aria-label" not in tag and "id=" not in tag
                    and "{..." not in tag
                    and 'type="hidden"' not in tag
                    and "type='hidden'" not in tag):
                findings.append(A11yFinding(
                    "A11Y005", n, stripped,
                    "input بلا aria-label وبلا id لربطه بـ label.",
                    "اربطه بـ <label htmlFor> أو أضف aria-label."))
    return findings


def propose_patch(local: list[str], findings: list[A11yFinding]) -> str:
    """Small reviewable unified diff for the two safest rules only.

    A11Y002 (focus ring) is mechanical. A11Y001 inserts a TODO placeholder
    on purpose: the accessible name must be written by a human who knows
    what the button does, so the patch is NOT mergeable as-is.
    """
    patched = list(local)
    for f in findings:
        i = f.line - 1
        if not (0 <= i < len(patched)):
            continue
        if f.rule == "A11Y002" and "focus-visible:" not in patched[i]:
            patched[i] = patched[i].replace(
                "outline-none",
                "outline-none focus-visible:ring-2 focus-visible:ring-offset-2",
                1)
        elif f.rule == "A11Y001" and "aria-label" not in patched[i]:
            patched[i] = patched[i].replace(
                "<button",
                '<button aria-label="TODO: describe this action"', 1)
    if patched == local:
        return ""
    diff = difflib.unified_diff(
        [l + "\n" for l in local], [l + "\n" for l in patched],
        fromfile="local (before)", tofile="local (proposed, review required)")
    return "".join(diff)


# --- Analysis ----------------------------------------------------------------

def _action_first(changes: list[Change],
                  findings: list[A11yFinding]) -> list[str]:
    """What the user should look at first, in plain language."""
    out = []
    for kind, label in (("missed_upstream", "تغيير أصل فائت"),
                        ("conflict", "تعارض دمج يدوي"),
                        ("differs_unknown_origin", "اختلاف مجهول المصدر")):
        hits = [c for c in changes if c.kind == kind]
        if hits:
            where = "، ".join(f"سطر {c.baseline_start}" for c in hits)
            out.append(f"{label}: {len(hits)} ({where}) — راجعها أولًا؛ "
                       "قد تكون إصلاح وصولية أو أمن.")
    for f in findings:
        out.append(f"وصولية {f.rule} سطر {f.line}: {f.message}")
    if not out:
        out.append("لا شيء عاجلًا: لا تغيير أصل فائتًا ولا تعارض ولا "
                   "ملاحظة وصولية من القواعد الحالية.")
    return out


def analyse(baseline: list[str], local: list[str],
            upstream: list[str], normalize: bool = True,
            baseline_meta: dict | None = None) -> dict:
    changes = classify(baseline, local, upstream, normalize)
    findings = check_a11y(local)
    summary: dict[str, int] = {}
    for c in changes:
        summary[c.kind] = summary.get(c.kind, 0) + 1
    meta = dict(baseline_meta or {"source": "explicit", "confidence": "high",
                                  "detail": "الأساس مُعطى صراحة من المستخدم."})
    meta.pop("lines", None)
    return {
        "mode": "three_way",
        "normalized": normalize,
        "baseline_meta": meta,
        "summary": summary,
        "action_first": _action_first(changes, findings),
        "changes": [asdict(c) for c in changes],
        "a11y_findings": [asdict(f) for f in findings],
        "proposed_patch": propose_patch(local, findings),
        "caveat": ("تصنيف استدلالي بسطور النص بعد تطبيع التنسيق، لا بمعنى "
                   "الكود؛ القصد والإصلاح لا يُثبتان آليًا. لا دمج تلقائي."),
    }


def analyse_two_way(local: list[str], upstream: list[str],
                    normalize: bool = True,
                    reason: str = "") -> dict:
    """Degraded mode: no baseline, so no invented classification."""
    changes = []
    for i1, i2, j1, j2 in _changed_blocks(local, upstream, normalize):
        changes.append(Change(
            "differs_unknown_origin", i1 + 1, i2,
            local[i1:i2], [], upstream[j1:j2],
            NOTES["differs_unknown_origin"]))
    findings = check_a11y(local)
    return {
        "mode": "two_way_degraded",
        "normalized": normalize,
        "baseline_meta": {"source": "none", "confidence": "none",
                          "detail": reason or "لم يُعطَ أساس ولم يُستنتج."},
        "summary": {"differs_unknown_origin": len(changes)} if changes else {},
        "action_first": _action_first(changes, findings),
        "changes": [asdict(c) for c in changes],
        "a11y_findings": [asdict(f) for f in findings],
        "proposed_patch": propose_patch(local, findings),
        "caveat": ("وضع متدهور بصراحة: بلا أساس لا يمكن التمييز بين تعديل "
                   "محلي مقصود وإصلاح أصل فائت. أعطِ الأساس، أو مرشحي "
                   "إصدارات الأصل، أو فعّل استنتاج git لتصنيف ثلاثي."),
    }


def _bytes_differ(a: Path, b: Path) -> bool:
    import hashlib
    def digest(p):
        h = hashlib.sha256()
        with open(p, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
        return h.hexdigest()
    try:
        return digest(a) != digest(b)
    except OSError:
        return True             # unreadable on one side: not identical


def analyse_directory(local_dir: str | Path, upstream_dir: str | Path,
                      baseline_dir: str | Path | None = None,
                      normalize: bool = True) -> dict:
    """Whole components folder: per-file reports + aggregate summary."""
    local_dir, upstream_dir = Path(local_dir), Path(upstream_dir)
    baseline_dir = Path(baseline_dir) if baseline_dir else None
    for label, root in (("local", local_dir), ("upstream", upstream_dir),
                        ("baseline", baseline_dir)):
        if root is not None and not root.is_dir():
            # A typo'd path in CI used to report "0 files compared"
            # and exit 0 — green over nothing.
            raise ValueError(f"{label} directory does not exist or is "
                             f"not a directory: {root}")

    def rel_files(root: Path) -> set[str]:
        # Follow symlinked subdirectories (components are often
        # linked in monorepos) with a visited-set against cycles;
        # rglob alone made them invisible without a word.
        import os
        found, visited = set(), set()
        for dirpath, dirnames, filenames in os.walk(root,
                                                    followlinks=True):
            try:
                real = Path(dirpath).resolve()
            except OSError:
                real = Path(dirpath)
            if real in visited:
                dirnames[:] = []
                continue
            visited.add(real)
            for name in filenames:
                p = Path(dirpath) / name
                if p.is_file() or p.is_symlink():
                    found.add(str(p.relative_to(root)))
        return found

    local_files, upstream_files = rel_files(local_dir), rel_files(upstream_dir)
    per_file, aggregate, skipped = {}, {}, []
    for rel in sorted(local_files & upstream_files):
        # A binary or non-UTF-8 file in the folder (icon, image) used to
        # crash the whole directory run with a traceback. Skip it by
        # name with the reason — declared, never silent, never counted
        # as compared.
        try:
            read = lambda p: p.read_text(encoding="utf-8").splitlines()  # noqa: E731
            if baseline_dir and (baseline_dir / rel).is_file():
                report = analyse(read(baseline_dir / rel),
                                 read(local_dir / rel),
                                 read(upstream_dir / rel), normalize)
            else:
                report = analyse_two_way(
                    read(local_dir / rel), read(upstream_dir / rel),
                    normalize,
                    reason="لا أساس لهذا الملف في مجلد الأساس.")
        except (UnicodeDecodeError, OSError) as e:
            # Skipped is not the same as identical: a binary that
            # differs upstream is a missed change, and CI must see
            # it. Compare bytes (chunked hash) to tell them apart.
            differs = _bytes_differ(local_dir / rel, upstream_dir / rel)
            skipped.append({"file": rel, "differs": differs,
                            "reason": f"{type(e).__name__}: {e}"})
            continue
        per_file[rel] = {"mode": report["mode"], "summary": report["summary"],
                         "a11y": len(report["a11y_findings"])}
        for kind, count in report["summary"].items():
            aggregate[kind] = aggregate.get(kind, 0) + count
    return {"files_compared": len(per_file), "per_file": per_file,
            "aggregate_summary": aggregate, "skipped": skipped,
            "only_local": sorted(local_files - upstream_files),
            "only_upstream": sorted(upstream_files - local_files)}


def render_markdown(report: dict, title: str) -> str:
    two_way = report.get("mode") == "two_way_degraded"
    out = [f"# تقرير انحراف مكوّن — {title}", "",
           f"> {report['caveat']}", ""]
    meta = report.get("baseline_meta", {})
    out += ["## الأساس", "",
            f"- المصدر: `{meta.get('source', '?')}` — الثقة: "
            f"`{meta.get('confidence', '?')}`",
            f"- {meta.get('detail', '')}", "",
            "## ابدأ من هنا", ""]
    out += [f"- {item}" for item in report.get("action_first", [])]
    out += ["", "## الخلاصة", ""]
    if report["summary"]:
        for kind, count in sorted(report["summary"].items()):
            out.append(f"- `{kind}`: {count}")
    else:
        out.append("- لا انحراف مكتشفًا بعد تطبيع التنسيق.")
    out += ["", "## التغييرات المصنفة", ""]
    for c in report["changes"]:
        out.append(f"### `{c['kind']}` — أسطر "
                   f"{'المحلي' if two_way else 'الأساس'} "
                   f"{c['baseline_start']}–{c['baseline_end']}")
        out.append(c["note"])
        labels = (("المحلي", "baseline_lines"), ("الأصل", "upstream_lines")) \
            if two_way else (("الأساس", "baseline_lines"),
                             ("المحلي", "local_lines"),
                             ("الأصل", "upstream_lines"))
        for label, key in labels:
            if c[key]:
                out.append(f"\n{label}:\n```tsx")
                out.extend(c[key])
                out.append("```")
        out.append("")
    out += ["## ملاحظات الوصولية (النسخة المحلية)", ""]
    if report["a11y_findings"]:
        for f in report["a11y_findings"]:
            out.append(f"- `{f['rule']}` سطر {f['line']}: {f['message']} "
                       f"الإصلاح المقترح: {f['patch_hint']}")
    else:
        out.append("- لا ملاحظة من القواعد الخمس الحالية (ليس شهادة وصولية).")
    out += ["", "## رقعة مقترحة (للمراجعة، لا تُطبق آليًا)", ""]
    out.append("```diff")
    out.append(report["proposed_patch"].rstrip() or "(لا رقعة آمنة مقترحة)")
    out.append("```")
    return "\n".join(out) + "\n"


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    p.add_argument("--baseline", help="baseline file (as originally copied)")
    p.add_argument("--local")
    p.add_argument("--upstream")
    p.add_argument("--candidates-dir",
                   help="dir of candidate upstream releases to infer baseline")
    p.add_argument("--infer-git", action="store_true",
                   help="infer baseline from the local file's git history")
    p.add_argument("--local-dir")
    p.add_argument("--upstream-dir")
    p.add_argument("--baseline-dir")
    p.add_argument("--no-normalize", action="store_true",
                   help="raw line comparison (measure formatting noise)")
    p.add_argument("--fail-on-actionable", action="store_true",
                   help="exit 1 if missed/conflict/a11y findings (CI)")
    p.add_argument("--title", default="component")
    p.add_argument("--json", action="store_true", help="JSON instead of Markdown")
    args = p.parse_args(argv)
    normalize = not args.no_normalize

    def read(path: str) -> list[str]:
        return Path(path).read_text(encoding="utf-8").splitlines()

    if args.local_dir and args.upstream_dir:
        try:
            report = analyse_directory(args.local_dir, args.upstream_dir,
                                       args.baseline_dir, normalize)
        except ValueError as e:
            print(f"خطأ إدخال / input error: {e}", file=sys.stderr)
            return 2
        print(json.dumps(report, ensure_ascii=False, indent=2)
              if args.json else
              "\n".join([f"ملفات قورنت: {report['files_compared']}",
                         f"الخلاصة: {report['aggregate_summary']}",
                         f"محلي فقط: {report['only_local']}",
                         f"أصل فقط: {report['only_upstream']}"] +
                        [f"- {rel}: {info['mode']} {info['summary']} "
                         f"وصولية={info['a11y']}"
                         for rel, info in report["per_file"].items()] +
                        [f"- تُخطّي {sk['file']}: {sk['reason']}"
                         for sk in report["skipped"]]))
        # --fail-on-actionable used to be silently ignored in directory
        # mode: CI stayed green over missed upstream fixes and conflicts.
        if args.fail_on_actionable and (
                report["aggregate_summary"].get("missed_upstream")
                or report["aggregate_summary"].get("conflict")
                or report["aggregate_summary"].get(
                    "differs_unknown_origin")
                or report["only_upstream"]
                or any(sk["differs"] for sk in report["skipped"])
                or any(info["a11y"]
                       for info in report["per_file"].values())):
            return 1
        return 0

    if not args.local or not args.upstream:
        p.error("--local and --upstream are required (or --local-dir/"
                "--upstream-dir)")
    local, upstream = read(args.local), read(args.upstream)

    if args.baseline:
        report = analyse(read(args.baseline), local, upstream, normalize)
    elif args.candidates_dir:
        candidates = {f.name: read(str(f))
                      for f in sorted(Path(args.candidates_dir).iterdir())
                      if f.is_file()}
        inferred = infer_baseline_from_candidates(local, candidates)
        report = (analyse(inferred["lines"], local, upstream, normalize,
                          inferred) if inferred["accepted"] else
                  analyse_two_way(local, upstream, normalize,
                                  inferred["detail"]))
    elif args.infer_git:
        inferred = infer_baseline_from_git(args.local, upstream)
        report = (analyse(inferred["lines"], local, upstream, normalize,
                          inferred) if inferred["accepted"] else
                  analyse_two_way(local, upstream, normalize,
                                  inferred["detail"]))
    else:
        report = analyse_two_way(local, upstream, normalize)

    print(json.dumps(report, ensure_ascii=False, indent=2) if args.json
          else render_markdown(report, args.title), end="" if not args.json
          else "\n")
    if args.fail_on_actionable and (
            report["summary"].get("missed_upstream")
            or report["summary"].get("conflict")
            or report["summary"].get("differs_unknown_origin")
            or report["a11y_findings"]):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
