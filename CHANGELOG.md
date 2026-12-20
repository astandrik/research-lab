# Changes

## 0.2.0 · Research Memory & Lean Workflow

Released on 2026-12-20 · [DOI 10.5281/zenodo.25446185](https://doi.org/10.5281/zenodo.25446185)

| Change | How to try it |
| --- | --- |
| Find a method used in another track | Describe a concrete obstacle in `brief --stage blocked` or use `methods --cross --track TOPIC "obstacle"`. |
| Retrieve useful questions when exact evidence is missing | Use a structured identifier or distinctive wording. Inspect the source via `trail`. Registered full track titles also work. |
| Deduplicate OpenResearch reports | Add `--orx-result ID:POINT` to `note`. A different summary under an existing key requires review. |
| Reduce the diagnostic delay for interactive Lean trials | Use `agent` or `session` on 4.33.1 or 4.37.0. Verify the output field `report_delay_ms`. The stock override remains available. |
| Give agents a next step in compact and full briefs | See `tools.agent` on `proof` and `verify` and `tools.session` on `lean` and `performance`. |

### Compatibility with 0.1.0

Keep a private backup of the earlier checkout and its state. Close its trial processes before upgrading. Unpack into a fresh directory. For a trusted existing notebook, work with a private copy of its entire `.lab/` directory, including local SDKs and retained objects. Keep any separately supplied, trusted `knowledge/` inputs alongside it. Keep the original copy intact. Never redistribute private state. Check `./lab doctor` if you have a pinned SDK, then inspect `./lab history` and `./lab status JOB`.

The format for existing records, IDs and receipts is unchanged. No migration step is required. The CLI retains `methods` without `--cross`, `--origin openresearch`, `--once` and the existing correction links. Consumers of compact JSON should accept the additional optional fields in [Usage](USAGE.md). New result keys cannot retroactively identify an unkeyed report. Avoid mixing writers from different versions.

An isolated upgrade test created seven synthetic records and a replayed proof on 0.1.0. The new version read all eight IDs without rewriting the records, reused the old proof in a new theorem, and retired dependent conclusions when a premise was corrected. This test covers one local POSIX environment.

### Verification boundaries

Offline tests use Python 3.11 and 3.14. Lean integration checks use the bundled examples, trusted SDKs and the standard library on macOS arm64. Run each test in a disposable checkout with a matching SDK installed.

```sh
python3.14 -IB scripts/check_lean.py --lean 4.33.1
python3.14 -IB scripts/check_lean.py --lean 4.37.0
```

| Proof of `Demo.double_even` | 4.33.1 | 4.37.0 |
| --- | --- | --- |
| Original `omega` in the unchanged example | `propext`, `Quot.sound` | `propext`, `Quot.sound`, `Classical.choice` |
| Trial edit using `Nat.two_mul` and `Nat.mul_mod_right` | `propext` | `propext` |

The script checks those sets explicitly. The original example, its source hash and its reference axiom set remain unchanged. A successful type check alone does not imply matching axioms.

No integration claim is made here for other operating systems, other Lean versions, Mathlib builds, external services or optional profilers. Tool hints do not change editor settings or start remote work.

## 0.1.0

Initial public notebook with local evidence history, negative results, scoped corrections, optional Lean verification, kernel replay, direct reuse and a synthetic parity example.
