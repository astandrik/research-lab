# Research Lab

**0.2.0 · Research Memory & Lean Workflow** · [DOI 10.5281/zenodo.25446185](https://doi.org/10.5281/zenodo.25446185)

[По-русски](README.ru.md) · [Usage and safety](USAGE.md) · [Agent skill](skill/research-lab/SKILL.md) · [Changes](CHANGELOG.md)

Research Lab is a local notebook for researchers and agents. It keeps the evidence behind a decision, the assumptions that limit it and the reason to revisit a failed attempt. An optional Lean 4 workflow checks trusted files in isolated trials.

A clean checkout contains synthetic examples and an empty ledger. The notebook runs offline with Python 3.11 or later, SQLite with FTS5 and a local POSIX filesystem with file locking and hard links. There is no account, background service or package installation step for the core workflow.

## First five minutes

Run these commands from the unpacked project root. The launcher finds an available Python interpreter. If your archive extractor dropped the executable bit, use `sh ./lab`.

```sh
./lab list
./lab brief --compact --stage proof --track double parity
./lab search double_even
./lab search double_even --only replayed
```

The first search finds `Demo.double_even` in the bundled source. The second search should return no matches until a replay has succeeded.

### Save a counterexample and its retry condition

```sh
./lab note double --stage proof --kind negative \
  --question "Does parity extend to any sum?" \
  --finding "0 + 1 is odd" --scope "Arbitrary operands" \
  --evidence "Compute (0 + 1) % 2" \
  --retry-if "Assume equal parity" --next "Test the restricted claim"
./lab brief --compact --stage proof --track double parity
```

The brief includes the retry condition. Repeating the same note returns the existing ID. Inspect a source with `./lab trail ID`, correct it with `--replaces ID` and inspect earlier revisions with `./lab history ID`. Corrections retire dependent results linked through `applies` and `derived-from` until rechecked.

### Find a method from a different topic

```sh
./lab note tables --stage verify --kind experiment \
  --question "Can a table lookup be reused?" \
  --finding "Cached duplicate inputs and compared every output." \
  --scope "One fixed table" --evidence "Synthetic example, four lookups" \
  --next "Compare the same workload with unique inputs"
./lab methods --cross --track tiling "Too many repeated states in a search"
./lab brief --compact --stage blocked --track tiling "Too many repeated states in a search"
```

Expect a `cache` lead from `tables` with a record ID and a proposed check. The notebook does not apply the method or record a successful transfer. Read the source, test it on the new input and only then link a new result using `--about ID --relation applies`. The original `./lab methods parity` command still lists methods attached to declarations.

If direct evidence is missing, `library.fallback` can show related questions. The matching rules and the distinction between a question and a finding are in [Usage](USAGE.md).

### Avoid duplicate external reports

```sh
./lab note tiling --stage verify --kind observation \
  --question "Does the grid admit a covering?" \
  --finding "The external calculation reports a covering." \
  --scope "One small grid" --evidence "Synthetic external report" \
  --next "Reconstruct the covering locally" --orx-result demo-7:cover
./lab find --track tiling demo-7:cover
```

Use a short non-sensitive key for each result or point from OpenResearch. A paraphrase returns the existing ID and `review_required: true`. A changed input digest is rejected. An entry stays `reported-only` until separately checked. The CLI makes no request to OpenResearch.

## Check a trusted Lean file

Lean can execute code. Only use a trusted SDK and trusted inputs in a disposable checkout. Set `LEAN_SDK` to the directory containing `bin/lean` and `bin/leanchecker`. The setup script makes a private copy and checks the compiler revision. It never downloads a toolchain.

```sh
python3.14 -IB scripts/install_runtime.py 4.33.1 --sdk "$LEAN_SDK"
./lab doctor --lean 4.33.1
./lab agent --case double --once --replay
```

Substitute your Python 3.11+ command if needed. For repeated edits, omit `--once`. Try `./lab agent --case double --replay` and enter `goal 7 3`, `check` and `finish` on separate lines. The interactive server requests immediate diagnostics on 4.33.1 and 4.37.0. Each edit still waits for the current revision. Final verification uses a fresh process.

### Reuse a checked proof

```sh
./lab agent --source examples/demo/Double.lean --target Demo.double_even --lean 4.33.1 --once --replay
./lab search Demo.double_even --only replayed --unit local
```

Set `PROOF_ID` to the returned reusable record ID. The second trial must directly reference that theorem in its proof term.

```sh
./lab agent --source examples/reuse/Shift.lean --target Demo.shift_even \
  --lean 4.33.1 --using "$PROOF_ID" --once --replay
```

An ID beginning with `L` identifies a source match. The CLI accepts only a reusable local trial from the same pinned environment as an import.

## Tests and upgrades

```sh
python3.14 -IB -m unittest discover -s tests -v
```

The offline suite needs no Lean SDK. In a disposable checkout with the corresponding SDK installed, run `python3.14 -IB scripts/check_lean.py --lean 4.33.1` or select `4.37.0`. This creates local trials and records. The included `omega` proof uses one additional axiom on 4.37.0. The test also checks an explicit proof on each version. See [compatibility and upgrade notes](CHANGELOG.md).

## Attribution

Released material is offered by Research Lab Contributors under the [MIT license](LICENSE) to the extent of their rights. OpenAI Codex generated and adapted substantial parts of the code, synthetic examples, tests and documentation. See [AI participation](AI_USAGE.md), [provenance and external tools](THIRD_PARTY.md) and [citation metadata](CITATION.cff).

Cite the exact version used in your work. Research Lab Contributors. (2026). [Research Lab 0.2.0](https://doi.org/10.5281/zenodo.25446185) [Computer software]. Zenodo. The [project DOI](https://doi.org/10.5281/zenodo.25410581) covers all versions.
