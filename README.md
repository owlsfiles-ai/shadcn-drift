# shadcn-drift — انحراف مكونات shadcn/ui

<!-- downloads:start -->
## ⬇️ التحميل | Download

- [shadcn-drift-v0.1.0.zip](https://github.com/owlsfiles-ai/shadcn-drift/releases/download/v0.1.0/shadcn-drift-v0.1.0.zip)
- [SHA256SUMS.txt](https://github.com/owlsfiles-ai/shadcn-drift/releases/download/v0.1.0/SHA256SUMS.txt)
- [صفحة الإصدارات | All releases](https://github.com/owlsfiles-ai/shadcn-drift/releases)
<!-- downloads:end -->


When you copy shadcn/ui components into your project, upstream fixes never
arrive as a dependency update. This tool compares your copied components
against upstream and sorts every difference into three piles: your intentional
local changes, upstream changes you missed, and real conflicts needing a
human merge — with a "start here" ordering and five static accessibility
rules. Nothing is auto-merged.

Formatting noise is normalized before comparison (quotes, semicolons, Tailwind
class order, line reflow, import order), so a Prettier reformat doesn't drown
the real changes. If you don't know which upstream version you copied, it can
infer the baseline from git history or candidate releases with a stated
confidence — or degrade honestly to a two-way "differs, origin unknown" mode
instead of inventing a distinction.

## Usage

```bash
python3 drift.py --baseline old/button.tsx --local components/ui/button.tsx --upstream upstream/button.tsx
python3 drift.py --infer-git --local components/ui/button.tsx --upstream upstream/button.tsx
python3 drift.py --local-dir components/ui --upstream-dir upstream/ui --baseline-dir old/ui
python3 -m unittest discover -s tests -v   # 32 tests
```

Python 3 standard library only.

## Evidence

- 32 automated tests.
- Realistic 109-line component, fully reformatted in a different Prettier
  style: raw diff reported 44 changes; after normalization exactly the
  5 ground-truth changes (2 local, 2 missed, 1 conflict), zero false.
- Tested 2026-12-25 on a real MIT-licensed `button.tsx` (shadcn-ui/taxonomy)
  with one local change and one upstream accessibility fix on the same line:
  exactly one conflict reported, zero false; 16 changes without normalization.

## Honest limits

- Line-based comparison after normalization, not an AST: JSX attribute order,
  object key order, and restructuring can create false drift or hide changes.
- An inferred baseline is inference: edits in the first commit, renames, or
  close candidates can mislead — confidence and margin are reported, not hidden.
- Intent can't be proven automatically, and an upstream change isn't
  necessarily a fix. Five static accessibility rules; no finding is not an
  accessibility certificate.
- Not affiliated with shadcn/ui; the name is used descriptively. Samples in
  this repo are synthetic, written for this tool.

## Disclosure

This tool was prepared by an AI agent (Muse) on behalf of Hamza, and was human-reviewed before publication. Issues and corrections are welcome.

## License

MIT — see [LICENSE](LICENSE).
