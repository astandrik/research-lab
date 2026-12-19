# Usage and safety

## What each result means

| Evidence | What was checked | Limits |
| --- | --- | --- |
| Source match | A declaration header was found by a lightweight scanner. | A lexical or formula match can be wrong. No proof was executed. |
| Observation | A scoped record was saved with its evidence and next action. | The record can be mistaken. External reports remain attributed as reports. |
| Lean check | A separate compiler built an object. A second file imported that object and audited named targets and their axiom lists. | The bundled case has a frozen statement contract. A standalone trial checks its original declaration prefix, target owner and theorem kind. |
| Replay | The corresponding Lean tool rechecked the module or selected export, depending on the SDK. | This uses the same toolchain family. It does not independently establish mathematical intent or validate Python code. |
| Bounded reply | An enumerated result matches the full histogram for the specified finite domain. | It supplies no evidence about larger inputs and does not authenticate the submitter. |

The axiom policy admits subsets of `propext`, `Classical.choice` and `Quot.sound`. Inspect the receipt for the actual set. A direct reference in the proof term is required for a trial importing a retained theorem with `--using`.

## Trusted local input

Lean and its build tools can execute commands. Use a disposable checkout and trusted files and toolchains. Treat files in the state directory as private. Receipts and hashes detect many accidental changes. Someone with write access to the entire state could replace both records and evidence.

- Only explicitly selected, trusted standalone proof files are supported. Use an ordinary named `theorem` or `lemma` with a `:= by` body. Project-specific imports and arbitrary build options require the project's own verifier.
- `--project DIR` reads the owning project's toolchain and checks known dependency pins if a Lake manifest is present. The lab copies one source. The original project remains the authority on acceptance.
- The public index contains a source example. It can suggest a theorem before proof verification. Review the statement and context. Import only a replayed local trial from the appropriate SDK.
- The optional local diagnostic path is disabled unless specifically enabled with compatible privately supplied assets. No device-specific engine, configuration, performance claim or machine benchmark is part of this release.

## Optional SDK setup

Supply a trusted release directory. The installer compares the compiler commit, stores selected executable fingerprints and records any local library roots. It does not verify a publisher signature or initiate a download. Use `./lab doctor --lean VERSION` to recheck that copy. A project without a configured SDK can still use the notebook.

When using Mathlib, provide `--mathlib DIR` to the installer alongside `--sdk DIR`. This expects a prebuilt, trusted Git checkout with the pinned revision, its compiled libraries in `.lake/build/lib/lean` and packages in `.lake/packages`. Matching revisions do not establish the provenance of prebuilt objects. Do your own clean build first. A null Mathlib pin denotes an SDK-only entry.

## Session protocol

```sh
./lab agent --case double --replay
```

The command starts a foreground server and emits JSON lines. Wait for the diagnostics, then try `status`, `goal 7 3`, `check` and `finish`, one line at a time. `finish` closes the server and starts fresh verification if the latest revision is valid. `quit` closes the session without that verification. Repeated checks of the same input can reuse diagnostics. A clean response from the running server alone cannot authorize reuse.

A line containing a JSON object with the keys `sha256`, `replace` and `with` requests a single unambiguous replacement in the job copy. Use the latest SHA-256 and preserve the original statement. Never send secrets to the session.

## Local exchange

After a check of the built-in case, use the job ID with `./lab request JOB`. Inspect the returned directory before sharing anything. Creating the packet sends no message. If a reply is authorized, save a JSON reply there as `reply.json` and run `./lab review JOB REQUEST_ID`. The checker validates the identifiers and exact histogram. The only bundled question concerns doubling the 128 natural numbers from 0 through 127.

## Data boundaries

The local ledger and trial records live in `.lab/`. They may contain user prompts, file content, proofs, activity times, local diagnostics and links. The optional `knowledge/` directory contains local seed records if supplied. Both directories are excluded from the distribution. Ignore patterns are a convenience. Before sharing, inspect the actual archive contents separately and never include the working state.

Run the public CLI from the project root. If an agent uses it from another project, give it the absolute path to this chosen copy and the scope it may inspect. The included skill is optional. No environment permissions, model integration or publication action are configured.
