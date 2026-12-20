# Licensing and provenance

The [MIT license](LICENSE) covers project-owned material distributed in this software package. Preserve the copyright and permission notice when distributing copies or substantial portions. The template is from [SPDX, MIT, v3.26.0](https://github.com/spdx/license-list-data/blob/v3.26.0/text/MIT.txt). The year and collective credit have been filled in.

## Included material

| Files | Origin and scope |
| --- | --- |
| `lab`, `labcore/` | Selected and adapted project implementation, including the parser, receipt checks, record history and search. The source-only index uses the project's schema and indexing logic. No historical proof database ships with it. |
| `examples/`, `catalog/` | Synthetic demonstrations from 0.1.0, updated routing settings, source hashes and upstream version identifiers. Public revision identifiers identify dependencies. No external package sources or compiled modules are embedded. |
| `scripts/`, `tests/` | Adapted project controls and newly written setup and integration checks. Some test strings intentionally contain invalid proofs. |
| `skill/`, documentation and metadata | Updated portable public instructions and release material for 0.2.0. No installed personal skill collection or account configuration is included. |

[AI contribution statement](AI_USAGE.md) describes how these materials were generated and reviewed. The source snapshot lacked a repository license and commit history. The project credit and choice of MIT were supplied by the maintainer. A scan for notices and dependency imports cannot prove ownership. MIT applies only to rights the contributors can grant. If third-party material is identified, resolve the applicable terms and preserve required notices before distribution.

### Changes in 0.2.0

The base distribution is Research Lab 0.1.0. Its MIT text and collective copyright notice are preserved without modification. The matching rules, local record handling, session changes and new tests are adapted from project work or written for this release. Only the portable portions are included. New examples describe synthetic workloads. No third-party skill packs, model output logs, software archives or external data sets are repackaged.

## External components

| Component | Role | Upstream terms |
| --- | --- | --- |
| Python | Interpreter and standard library | [Python license and notices](https://docs.python.org/3/license.html) |
| SQLite with FTS5 | Local search through Python's sqlite3 module | [SQLite public domain dedication](https://www.sqlite.org/copyright.html) |
| Lean 4, Std, leanchecker and optional leanexport | User-supplied SDK for proof checks | [Lean 4.33.1](https://github.com/leanprover/lean4/blob/v4.33.1/LICENSE) and [4.37.0](https://github.com/leanprover/lean4/blob/v4.37.0/LICENSE), Apache-2.0 for the main project. Check the SDK's additional component notices. |
| Mathlib | Optional user-supplied compiled library | [Mathlib license](https://github.com/leanprover-community/mathlib4/blob/v4.37.0/LICENSE), Apache-2.0. Check the licenses of each transitive package separately. |
| leanprof | Optional advice for local profiling | [0.2.1 license](https://github.com/lambdaclass/leanprof/blob/v0.2.1/LICENSE), MIT |
| Lean Beam MCP | Optional advice for checking independent tactic alternatives | [0.2.0 license](https://github.com/leanprover/lean-beam/blob/v0.2.0/LICENSE), Apache-2.0 |
| Codex, OpenResearch and any local diagnostic engine | Optional user-managed tools or services | Governed by their own terms. No service client, access rights, model, engine or endorsement is supplied. |

No third-party runtime, interpreter, wheel, compiler, external corpus, paper, binary optimizer, toolchain cache or test database is redistributed here. The setup script can copy a trusted SDK or compiled libraries to a user's private state. Keep any such checkout private. Inspect separately before redistributing any added materials.
