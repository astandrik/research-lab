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

## How the brief selects evidence

- `library.experience` contains matching current records. Inspect `source_track` and the recorded scope before transferring a finding.
- `library.fallback` contains up to two questions to inspect when no direct result fits. Matching prefers a shared structured identifier or at least two distinctive six-character word prefixes. It favors the requested track and suppresses ambiguous cross-track matches. A same-track recency fallback can still appear when there is no content match. Findings are omitted.
- `library.method_leads` proposes one technique for a concrete query, or up to two distinct techniques for a blocking problem. It can appear alongside a direct result. The rule-based matcher understands selected English and Russian phrases. Its coverage is limited. A record needs supporting evidence and scope. Source text is never executed. A suggestion does not count as use.
- `./lab methods --cross --track TOPIC "obstacle"` searches current records from other tracks. Methods include caching, pruning, a small counterexample, an independent check, exhaustive enumeration, batching, process-tree memory and rounding. The ordinary `methods` command still searches the catalog.
- `tools.agent` on `proof` and `verify` gives a template for iterative Lean edits. On `lean` and `performance`, `tools.session` gives options for choosing tools. A brief does not launch a server, profiler or external service. A paused brief offers no tool hints. Existing notes may still be visible to an authorized reader.

Use a stable lowercase track ID or an unambiguous full title from `catalog/tracks.json`. For example, `"Parity after doubling"` resolves to `double`. An existing valid lowercase slug takes precedence. A lookup does not rename an earlier record or change its ID.

## External report keys

`./lab note TRACK --orx-result ID[:POINT] …` stores a local report with `origin=openresearch` and `provenance=reported-only`. Use an opaque label for the individual answer, and a different point suffix for each distinct observation. Do not include a conversation URL, account name, private path, access token or raw transcript.

The ID is 1–128 ASCII characters, the optional point 1–64. Each starts with a letter or digit. Subsequent characters can also include period, hyphen or underscore. The colon separates the two parts.

| Submitted in the same track | Result |
| --- | --- |
| A fresh key | A new local record |
| Same key and identical content | The existing ID with `created=false` |
| Same key and a different summary | The existing ID with `review_required=true` and no overwrite |
| A changed, added or removed `--input-sha256` for the same key | Rejected. Inspect the source and use a distinct key for a different input. |

This local deduplication relies on POSIX file locks. Use `./lab find --track TRACK ID:POINT` and `./lab trail ID` to review a stored report. A source with `--origin openresearch` alone has only the existing content-based identity. The CLI cannot infer a stable remote key for an old note. An independent check should be a separate record with `--about ID --relation tests`. Linking a check documents a relationship. Inspect the check's result before treating the claim as verified.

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

## Choosing a Lean workflow

For a file in your own trusted project, set `FILE` to its absolute path, `FULL_NAME` to the fully qualified theorem name and `PROJECT` to its owning directory containing `lean-toolchain`. Use a standalone file without additional project imports. For the bundled example use `--case double` instead.

```sh
./lab agent --source "$FILE" --target "$FULL_NAME" --project "$PROJECT" --replay
```

On pinned SDKs 4.33.1 and 4.37.0 the interactive client requests `-Dserver.reportDelayMs=0`. Check the `report_delay_ms` field for zero. The server must still publish diagnostics for the current revision. On optimized startup failure the client retries once on the stock SDK without this option. Use `RESEARCH_LAB_STOCK=1 ./lab agent --case double --replay` to request the stock baseline. The option leaves the editor, global settings, one-shot checks and final verification unchanged.

Use the following only if available, compatible and appropriate in a trusted copy.

- For a costly tactic, start with `leanprof elab --compact --heartbeats --out profile.json Proof.lean` using an unused output path. For more detail replace `--compact` with `--why`. Check the matching SDK and successful compilation, `complete=true`, zero errors for each file and the absence of panic messages. Exact attribution also needs `provenance.build.driver=true`, `exact_ranges=true` and nonempty ranges. If the driver falls back to text matching, use the built-in `lean --profile` for coarse timing. Compare elapsed time as well as heartbeats.
- Keep an existing LSP for short edits. If Lean Beam MCP is already open on this copy, use `lean_sync` and `lean_run_at_handle`, then pass the same starting handle to each independent `lean_run_with`. Get a new handle after changing the file. Require success, no diagnostics at error level and explicitly empty `proof_state.goals`. A successful `skip` can leave a goal unsolved. Recheck the chosen branch in the complete file. Only close resources you own.

The public build gives advice for these tools. It does not bundle or automatically start either optional tool.

## Local exchange

After a check of the built-in case, use the job ID with `./lab request JOB`. Inspect the returned directory before sharing anything. Creating the packet sends no message. If a reply is authorized, save a JSON reply there as `reply.json` and run `./lab review JOB REQUEST_ID`. The checker validates the identifiers and exact histogram. The only bundled question concerns doubling the 128 natural numbers from 0 through 127.

## Data boundaries

The local ledger and trial records live in `.lab/`. They may contain user prompts, file content, proofs, activity times, local diagnostics and links. The optional `knowledge/` directory contains local seed records if supplied. Both directories are excluded from the distribution. Ignore patterns are a convenience. Before sharing, inspect the actual archive contents separately and never include the working state.

Run the public CLI from the project root. If an agent uses it from another project, give it the absolute path to this chosen copy and the scope it may inspect. The included skill is optional. No environment permissions, model integration or publication action are configured.
