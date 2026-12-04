# AGENTS.md

Instructions for coding agents and contributors working in this repository. Humans: read [README.md](README.md) first.

## What this is

VIAG (Verifiable Inference and Action Gating) is a Draft Ethereum Request for Comments (`ERC`) specification, standalone Solidity `^0.8.20` interface library, and reference contract suite for verifying offchain machine learning inference claims on Ethereum and gating contract state transitions on verified outcomes. It standardises cryptographic binding, assurance disclosure, and state-machine liveness invariants; it is not an audited production vault or an ML accuracy benchmark.

## Read before you write code

1. [erc/erc-draft.md](erc/erc-draft.md): normative EIP-1 specification, wire ABI signatures, rationale, and security considerations.
2. [src/VerifiableInference.sol](src/VerifiableInference.sol): canonical enums, `InferenceClaim`, `InferenceClaims` library, and ERC-165 interfaces (`IInferenceVerifier`, `IAsyncInferenceVerifier`, `IInferenceActionGate`).
3. [docs/research-systems.md](docs/research-systems.md) and [docs/research-landscape.md](docs/research-landscape.md): EVM gas, calldata, blob, scalar-field derivations, and ecosystem comparisons.

`erc/erc-draft.md` wins over `src/VerifiableInference.sol`; `src/VerifiableInference.sol` wins over `src/reference/` and `README.md`. When changing an interface or rule, update the spec, the Solidity code, the unit/invariant tests, and the gas snapshot in the same change.

## Hard rules

1. Every claim binding has a negative-control test in [test/VerifiableInference.t.sol](test/VerifiableInference.t.sol) showing a mismatch reverts or returns `(false, AssuranceClass.Unverified)`.
2. Stateful Foundry invariants S1 to S5 in [test/ReferenceWithdrawalGate.invariant.t.sol](test/ReferenceWithdrawalGate.invariant.t.sol) and the canonical test vector (`0x17a7b7af8c89505f5ab74c6233a7fc4d862ac9df4fa5e6986bb7d7caf56b6852`) must stay green.
3. Keep zero git submodules so a fresh clone compiles and runs offline; `src/` must compile cleanly under both `solc 0.8.20` and `solc 0.8.28`.
4. Preserve `eipw` compliance in [erc/erc-draft.md](erc/erc-draft.md): exact YAML preamble order, 8 mandatory H2 headings, first-mention `./eip-<N>.md` links on merged proposals, zero backticked `EIP-N`/`ERC-N` spans, and zero non-RFC external URLs.
5. Claims match the mechanism: say "verified", "proof-gated", "bound", "attested". Never write "provably safe", "unhackable", or unqualified "trustless", and never present `SignerAttested` or `TeeAttested` as a cryptographic validity proof.
6. Every published number carries its unit, formula, conditions, and source.
7. No secrets, private keys, `.env` files, personal home paths, or binary proof/model artefacts in git.
8. Opening upstream pull requests to `ethereum/ERCs`, posting on Ethereum Magicians, pushing remotes, or deploying contracts requires explicit owner approval.

## Commands

```sh
make check              # everything CI runs: fmt-check, build, test, gas-check, hygiene
make fmt                # format Solidity files with forge fmt
make fmt-check          # verify Solidity formatting
make build              # compile src/ and test/
make test               # run unit, fuzz, negative-control, and stateful invariant tests
make gas                # regenerate .gas-snapshot
make gas-check          # check gas against .gas-snapshot
make hygiene            # check 0 em/en dashes, smart quotes, markdown links, and eipw rules
forge test --match-test test_InterfaceIdsAndCanonicalVectors -vvv  # run one test
forge build --use 0.8.20 && forge build --use 0.8.28               # verify compiler range
```

## Style

- Solidity: `SPDX-License-Identifier: CC0-1.0`, `pragma solidity ^0.8.20;`, NatSpec on every `external` and `public` function, custom errors instead of revert strings, no upgradeable proxies.
- Prose: plain, short sentences in active voice. Zero em dashes or en dashes: use commas, colons, periods, or parentheses. British spelling in repository documentation (`licence` as noun, `organisation`, `behaviour`).

## Layout

| Path | Role |
| --- | --- |
| `erc/erc-draft.md` | Submission-ready EIP-1 / `eipw` Draft ERC specification |
| `erc/ethereum-magicians-post.md` | Fellowship of Ethereum Magicians discussion starter |
| `erc/companion-notes.md` | Co-author brief, PR checklist, Sekisho mapping, and open questions |
| `src/VerifiableInference.sol` | Standalone normative types, `InferenceClaims` library, and ERC-165 interfaces |
| `src/reference/` | Modular reference verifiers (`ZkVmWrappedVerifier`, `Eip712SignerVerifier`, `AsyncSettlementVerifier`) and `ReferenceWithdrawalGate` |
| `test/` | Offline unit, negative-control, fuzz, and stateful invariant (`S1` to `S5`) Foundry suites |
| `docs/` | EVM proof-mechanics derivations (`research-systems.md`), ERC/zkML survey (`research-landscape.md`), and SVG diagram |
| `scripts/check_hygiene.py` | Stdlib check for dashes, smart quotes, relative links, and `eipw` structure |
