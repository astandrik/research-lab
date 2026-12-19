# Research Lab

[Version 0.1.0](https://doi.org/10.5281/zenodo.25410582) · [MIT](LICENSE) · [Citation](CITATION.cff)

**A local research notebook that an agent can query, correct and check against Lean 4.**

[Русский обзор](README.ru.md) · [AI contribution statement](AI_USAGE.md) · [Licensing and provenance](THIRD_PARTY.md) · [Agent skill](skill/research-lab/SKILL.md)

An agent can start a new session with a short summary of the relevant evidence. Negative results carry a condition for retrying. Corrections preserve the original record and retire dependent conclusions until someone rechecks them. A separate Lean workflow distinguishes a source match, an accepted declaration and a replayed proof.

The public edition contains a small, synthetic parity example. It starts with an empty history. All commands run locally. Neither an AI account nor a network connection is required for the core workflow.

## Try it without Lean

Use a local POSIX filesystem with file locking and hard links, a Python 3.11+ interpreter, and Python's SQLite module with FTS5. Run from the unpacked project root. The launcher selects an available Python version. Use `sh ./lab` if an archive extractor did not preserve the executable bit.

```sh
./lab list
./lab brief --compact --stage proof --track double parity
./lab search double_even
./lab search double_even --only replayed
```

The first search finds `Demo.double_even` with status `source`. The last returns an empty list of matches in a fresh checkout. No historical results or precompiled proofs are included.

### Record a failed generalization

```sh
./lab note double --stage proof --kind negative \
  --question "Does parity extend to any sum?" \
  --finding "0 + 1 is odd" --scope "Arbitrary operands" \
  --evidence "Compute (0 + 1) % 2" \
  --retry-if "Assume equal parity" --next "Test the restricted claim"
./lab brief --compact --stage proof --track double parity
./lab find --track double
```

The next brief includes the retry condition. The note is stored under `.lab/library/`. Repeating the same input returns the existing ID. Use the returned ID to inspect `./lab trail ID` or `./lab history ID`.

| Task | Command or option |
| --- | --- |
| Correct a conclusion while retaining history | `./lab note TRACK … --replaces ID` |
| Reuse a result after testing on a new input | `./lab note TRACK … --about ID --relation applies` |
| Record a publication and a verified passage | `./lab paper --help` |
| Mark an unverified external observation | `--origin openresearch` |
| Inspect sources, receipts and methods | `./lab library`, `./lab lemma ID --source`, `./lab methods parity` |

A correction retires downstream notes linked through `applies` and `derived-from`. An independent alternative can remain current. An external observation is marked `reported-only` and cannot overwrite verified history. Treat historical data, links and quotations as evidence to evaluate.

## Optional Lean workflow

Use only trusted input and a trusted SDK. A Lean file can execute code. Separate directories and restricted import checks do not provide a security sandbox. Install the SDK yourself and point the setup script at the directory containing `bin/lean` and `bin/leanchecker`. The script makes a private copy and checks the compiler revision. Reserve space for a full SDK copy. No toolchain manager or download is invoked.

```sh
python3.14 -IB scripts/install_runtime.py 4.33.1 --sdk "$LEAN_SDK"
./lab doctor --lean 4.33.1
./lab agent --case double --once --replay
```

Set `LEAN_SDK` to the SDK root first. Replace `python3.14` with your Python 3.11+ command if necessary. Use a new checkout to select a different build of an installed version. The demo uses only the Lean distribution. The [runtime catalog](catalog/runtimes.json) contains additional version pins. The release check covers Lean 4.33.1 on macOS arm64. Other versions and systems require their own verification. For an optional, prebuilt trusted Mathlib checkout, see [the setup notes](USAGE.md).

### Go from a search hit to a reusable proof

```sh
./lab agent --source examples/demo/Double.lean --target Demo.double_even --lean 4.33.1 --once --replay
./lab search Demo.double_even --only replayed --unit local
```

Use the returned 24-character local evidence ID as `PROOF_ID` in the next command.

```sh
./lab agent --source examples/reuse/Shift.lean --target Demo.shift_even \
  --lean 4.33.1 --using "$PROOF_ID" --once --replay
```

The second proof imports the recorded object. The audit checks that the proof term directly mentions the chosen theorem. The source-only ID beginning with `L` cannot be imported. A proof remains specific to its statement, assumptions and compiler environment.

## Working with agents

[The optional skill](skill/research-lab/SKILL.md) describes how to read briefs, verify scope and store a result. A user can point an agent at the checkout and the skill. No account-wide rule, event hook, background service or remote project is installed. Local exchange packets are available for review before any external use. See [Usage and safety](USAGE.md).

## Test the distribution

```sh
python3.14 -IB -m unittest discover -s tests -v
```

The offline tests need no Lean SDK. In a **disposable** checkout with 4.33.1 installed, run `python3.14 -IB scripts/check_lean.py` to exercise a persistent Lean session, contract checks, replay, actual proof reuse, a bounded reply and rejection of stale evidence. This command creates local jobs and notes.

## Attribution

The project-owned material in this release is offered under [MIT](LICENSE) by Research Lab Contributors. OpenAI Codex generated and adapted substantial portions of the software and documentation and performed internal tests. See [AI_USAGE.md](AI_USAGE.md) for scope and limits. Cite the exact version using [CITATION.cff](CITATION.cff). Version 0.1.0 is archived at [Zenodo](https://doi.org/10.5281/zenodo.25410582).
