# AI contribution statement

**Research Lab 0.2.0 · 20 December 2026**

OpenAI Codex, an AI coding agent, generated and adapted substantial parts of this software. AI participation includes the design, implementation and testing of the workflow, the proof examples, the documentation, release metadata and preparation of the distribution. A human maintainer selected the goals and scope. This disclosure covers the inherited 0.1.0 code and the changes in 0.2.0.

## Who did what

| Area | Human direction | Work performed with OpenAI Codex |
| --- | --- | --- |
| Purpose and boundaries | The maintainer requested a local research notebook with reproducible checks, scoped reuse and preservation of unsuccessful attempts. | Codex developed the notebook, indexing, search, record linking and correction logic, and the trial workflow for trusted Lean code. |
| First public edition | The maintainer requested separation from active research, privacy review, licensing review and disclosure. The maintainer chose MIT and the collective credit Research Lab Contributors. | Codex selected a subset of the local implementation, replaced study data with synthetic examples, adapted runtime setup and documentation, and assisted with the 0.1.0 publication. |
| Scope of 0.2.0 | The maintainer chose five improvements and requested an isolated copy with compatibility and privacy checks. | Codex compared the earlier public distribution with later local work and adapted the five features. These are cross-track methods, question fallback, keyed OpenResearch reports, immediate Lean diagnostics on selected SDKs and brief tool guidance. |
| Examples and proofs | The maintainer requested independently checkable results. | Codex wrote the illustrative parity example and test inputs, compared the axiom sets of the original proof across SDKs and supplied an explicit alternative in a disposable trial. |
| Tests and quality checks | The maintainer specified compatibility, privacy and disclosure requirements. | Codex designed synthetic cases, ran automated tests, checked concurrent submissions, exercised a history upgrade, inspected failed checks, reviewed changes and revised tests or implementation. |
| Distribution | After the separate preparation step, the maintainer authorized publication of 0.2.0 on GitHub and Zenodo. | Codex drafted the English and Russian guides, agent instructions, changelog, license inventory, this disclosure and citation metadata, prepared the offline archive and checksums, and handled the uploads and release checks. |

## How to interpret the checks

- The same AI-assisted process produced the implementation and many of its tests. The checks provide internal evidence. The maintainer’s authorization to publish does not imply independent human review or external reproduction.
- A test initially classified a query saying “too slow” as an ordinary request. The test now checks the ordinary and blocking cases separately. This distinction affects how many method suggestions can appear.
- Lean and its kernel tooling perform the formal checks. The included example has the same statement on the two tested SDKs but the original tactic produces different axiom sets. See [Changes](CHANGELOG.md) for the observed difference. Kernel replay checks a particular proof and environment. It does not establish the user's mathematical intention, the correctness of Python, or general performance.
- Search and method matching use local rules, recorded evidence and SQLite. The core workflow does not require a model, model weights, an AI account or an external inference call. An agent chosen separately by the user can consume the results. A stored external report is not automatically verified.

## Provenance and limits

The earlier working tree did not preserve a complete commit history for its source components. This release was compared with the archived 0.1.0 distribution. A reliable per-line split between human and AI authorship, an exhaustive list of model versions and historical prompts, and a percentage of generated work are unavailable. The collective credit does not assert sole human authorship or endorsement by a tool provider.

The public package excludes private prompts and conversations, personal research records, unpublished manuscripts, machine-specific workspaces, raw experiment logs, SDKs and service credentials. The demos and tests use synthetic data. Maintainers remain responsible for checking the code, the scientific claims, the rights they can grant, and the accuracy of this statement.
