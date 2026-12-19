# Licensing and provenance

The [MIT license](LICENSE) covers project-owned material distributed in this software package. Preserve the copyright and permission notice when distributing copies or substantial portions. The template is from [SPDX, MIT, v3.26.0](https://github.com/spdx/license-list-data/blob/v3.26.0/text/MIT.txt). The year and collective credit have been filled in.

## Included material

| Files | Origin and scope |
| --- | --- |
| `lab`, `labcore/` | Selected and adapted project implementation, including the parser, receipt checks, record history and search. The source-only index uses the project's schema and indexing logic. No historical proof database ships with it. |
| `examples/`, `catalog/` | Newly prepared small demonstration files, routing settings, source hashes and upstream version identifiers. Public revision identifiers identify dependencies. No external package sources or compiled modules are embedded. |
| `scripts/`, `tests/` | Adapted project controls and newly written setup and integration checks. Some test strings intentionally contain invalid proofs. |
| `skill/`, documentation and metadata | Newly written public instructions and release material reflecting the project workflow. No installed personal skill collection or account configuration is included. |

[AI contribution statement](AI_USAGE.md) describes how these materials were generated and reviewed. The source snapshot lacked a repository license and commit history. The project credit and choice of MIT were supplied by the maintainer. A scan for notices and dependency imports cannot prove ownership. MIT applies only to rights the contributors can grant. If third-party material is identified, resolve the applicable terms and preserve required notices before distribution.

## External components

| Component | Role | Upstream terms |
| --- | --- | --- |
| Python | Interpreter and standard library | [Python license and notices](https://docs.python.org/3/license.html) |
| SQLite with FTS5 | Local search through Python's sqlite3 module | [SQLite public domain dedication](https://www.sqlite.org/copyright.html) |
| Lean 4, Std, leanchecker and optional leanexport | User-supplied SDK for proof checks | [Lean license](https://github.com/leanprover/lean4/blob/v4.33.1/LICENSE), Apache-2.0 for the main project. Check the SDK's additional component notices. |
| Mathlib | Optional user-supplied compiled library | [Mathlib license](https://github.com/leanprover-community/mathlib4/blob/master/LICENSE), Apache-2.0. Check the licenses of each transitive package separately. |
| Codex, OpenResearch and any local diagnostic engine | Optional user-managed tools or services | Governed by their own terms. No service client, access rights, model, engine or endorsement is supplied. |

No third-party runtime, interpreter, wheel, compiler, external corpus, paper, binary optimizer, toolchain cache or test database is redistributed here. The setup script can copy a trusted SDK or compiled libraries to a user's private state. A checkout containing that state is not a distribution archive. Inspect separately before redistributing any added materials.
