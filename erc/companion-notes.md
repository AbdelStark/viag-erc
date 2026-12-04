# Co-author brief: verifiable inference and action gating ERC

Date: 2026-12-04. Prepared for Abdelhamid Bakhta (`@AbdelStark`), Gabriel Fior (`@gabrielfior`), and Davide Crapis (`@dcrapis`). Companion file to [`erc-draft.md`](./erc-draft.md), [`src/VerifiableInference.sol`](../src/VerifiableInference.sol), [`src/reference/`](../src/reference/), [`ethereum-magicians-post.md`](./ethereum-magicians-post.md), [`docs/research-landscape.md`](../docs/research-landscape.md), and [`docs/research-systems.md`](../docs/research-systems.md).

## 1. Submission checklist and co-author header

`erc-draft.md` is formatted against `ethereum/ERCs` `config/eipw.toml` (`eipw` linter + HTMLProofer):

1. Adding co-authors. `erc-draft.md` currently lists `author: Abdelhamid Bakhta (@AbdelStark)` as initial author. Once Gabriel confirms co-authorship, update line 5 of `erc-draft.md` to:

```yaml
author: Abdelhamid Bakhta (@AbdelStark), Gabriel Fior (@gabrielfior)
```

If Davide also joins the author header, append his canonical ERC-8004 string:

```yaml
author: Abdelhamid Bakhta (@AbdelStark), Gabriel Fior (@gabrielfior), Davide Crapis (@dcrapis) <davide@ethereum.org>
```

2. Assigning the Magicians URL and ERC number. Open the discussion thread on [Ethereum Magicians](https://ethereum-magicians.org/) using the standalone post in [`ethereum-magicians-post.md`](./ethereum-magicians-post.md), copy the resulting thread URL (`https://ethereum-magicians.org/t/<slug>/<id>`) into `discussions-to:` on line 6 of `erc-draft.md`, and open a pull request to [`ethereum/ERCs`](https://github.com/ethereum/ERCs). When an ERC editor assigns a number `N`, set `eip: N` and rename the file to `ERCS/erc-N.md`.
3. Copying `src/` into `assets/erc-<N>/` for the upstream PR. In this companion repository, [`erc-draft.md`](./erc-draft.md) links directly to [`../src/VerifiableInference.sol`](../src/VerifiableInference.sol) in `Specification` and to the four modular contracts under [`../src/reference/`](../src/reference/) in `Reference Implementation` so every relative link resolves on disk. When opening the pull request to `ethereum/ERCs` under assigned number `N`, preserve the subdirectory layout by copying `src/VerifiableInference.sol` to `assets/erc-<N>/VerifiableInference.sol` and `src/reference/*.sol` to `assets/erc-<N>/reference/*.sol` (keeping each reference contract's `../VerifiableInference.sol` import intact), then rewrite `../src/` to `../assets/erc-<N>/` inside `ERCS/erc-<N>.md` to satisfy `eipw`'s `markdown-rel-links` rule.
4. Why external links sit in this document and the Magicians post. Under EIP-5757 and `markdown-rel-links` in `ethereum/ERCs`, links to GitHub repositories, arXiv papers, and vendor documentation fail CI inside `erc-draft.md`. Similarly, mentioning unmerged PR numbers such as `ERC-8274` (`ethereum/ERCs` PR `#1771`) inside `erc-draft.md` triggers `markdown-link-first` (`./eip-8274.md`) and breaks HTMLProofer. All external benchmarks, citations, and comparisons to unmerged PRs live here, in [`docs/research-landscape.md`](../docs/research-landscape.md), and in [`ethereum-magicians-post.md`](./ethereum-magicians-post.md).

## 2. Positioning against ERC-7007, ERC-8004, and recent drafts

Existing Ethereum proposals cover NFT content provenance, high-level agent discovery, or circuit-specific SNARK registries. None define a proving-system-agnostic claim digest paired with explicit assurance disclosure, staged settlement for large proofs, and safe state-machine rules for proof-gated contracts.

| Dimension | ERC-7007 (`Final`) | ERC-8004 (`Draft`, Davide Crapis et al.) | ERC-7992 (`Draft`) | PR `#1771` / ERC-8274 (`Unmerged PR`) | This draft (`erc-draft.md`) |
| :--- | :--- | :--- | :--- | :--- | :--- |
| Primary scope | AI-generated NFT content (`IERC721` extension) | Agent identity, reputation, and validation registries | Circuit-specific ZKML model registry and sync check | Stateless `IProofVerifier` + `agentId`-scoped `IAgentVerifier` | Universal inference claim binding, sync + async verifiers, and proof-gated contract actions |
| Asset or identity coupling | Requires inheriting `ERC-721` | Coupled to `ERC-721` `agentId` | Coupled to mutable `IERCZKMLRegistry` | Outer stateful interface coupled to `agentId` | None; works for bridges, vaults, ERC-7579 hooks, escrows, and ERC-8004 validators |
| Model commitment | Omitted from `verify(prompt, aigcData, proof)` | Unspecified (`requestUri` / offchain) | `ModelCommitment` hardcodes `circuitHash` and `vkHash`; owner can overwrite via `updateModel` | Unstructured per-call `bytes metadata` | Immutable `bytes32 modelCommitment` inside `InferenceClaim`, epoch-isolated per consumer |
| Numerical and decoding policy | Omitted | Omitted | Omitted | Unstructured `bytes metadata` | First-class `bytes32 policyCommitment` in `InferenceClaim` (quantization scale, `KL.bin`, exact-match argmax) |
| Domain and replay `context` | Omitted (replays across chains and contracts unless baked into raw `prompt`) | `requestHash` per validation call | Omitted | `taskId` + `agentId` on outer call only; omitted on `IProofVerifier` | Explicit `bytes32 context`: `actionContext(chainId, consumer, actionId)` or `bytes32(0)` for reusable claims |
| Assurance route disclosure | Single `bool` conflating zkML and opML | Arbitrary `0` to `100` `uint8 response` + untyped `bytes32 tag` | `bytes4 proofSystemId` on registry only | Free-form `string proofSystem()` (`"zk/sp1"`, `"tee/nitro"`) | Typed `AssuranceClass` returned atomically by `verifyInference` + bitmask policy check |
| Multi-MB proofs, blobs, and optimistic windows | Synchronous `view` + mutable `IERC7007Updatable` | Async request/response bus without proof semantics | Synchronous `bytes memory proof` only | Synchronous `view` on `IProofVerifier` | `IAsyncInferenceVerifier` (`Pending`, `Disputed`, `Settled`) feeding straight into `STATICCALL` `verifyInference` |
| Proof-gated safety (timeouts, timelocks) | None | Out of scope | None (`updateModel` allows instant swap) | None | Onchain input snapshotting, `reservedBalance`, bounded `deadline`, permissionless `triggerFallback`, `configDelay` + `configEpoch` |

### How this ERC plugs directly into ERC-8004

ERC-8004 (`IValidationRegistry`) intentionally leaves validator execution open: `validationResponse(requestHash, response, responseUri, responseHash, tag)` checks only `msg.sender == validatorAddress`. Without an underlying verification interface, every zkML, zkVM, optimistic, or TEE validator invents a custom claim format and callers reading `ReputationRegistry` or `ValidationRegistry` cannot tell whether `response == 100` came from an EOA hot key or a BN254 Groth16 proof.

With `erc-draft.md`, a smart contract registered as `validatorAddress` in ERC-8004 calls `IInferenceVerifier.verifyInference(claimDigest, evidence)`, enforces an acceptable `AssuranceClass` mask, and then submits `validationResponse(requestHash, 100, responseUri, claimDigest, bytes32(uint256(assurance)))`. ERC-8004 handles cross-organizational discovery and reputation; this ERC supplies the cryptographic verification and action-gating layer underneath it.

## 3. Mapping Sekisho onto the ERC

[Sekisho](https://github.com/Lucid-Computing/sekisho) (`docs/SPEC.md` and `docs/ARCHITECTURE.md` in that repository) motivated every invariant in `erc-draft.md` and maps onto VIAG with clean separation between protocol-wide interfaces and bridge-specific logic:

| Sekisho component | ERC primitive in `viag-erc` | Mapping details |
| :--- | :--- | :--- |
| `modelId` (FlashProve 32-byte commitment ID) | `InferenceClaim.modelCommitment` | Direct 32-byte mapping. |
| `PromptCodec` prompt prefix tokens (`0 .. P-1`) from stored `Features` | `InferenceClaim.inputCommitment` | Snapshotted inside `SekishoGate.queue()` from L1 bridge state (`amountBps`, 24-bucket hourly outflows, `count1h`, `newRecipient`). |
| Verdict token (`CLEAN_TOKEN` or `SUSPICIOUS_TOKEN` + EOS) | `InferenceClaim.outputCommitment` | `keccak256(output)` reconstructed onchain inside `settleAction` before calling the verifier. |
| `configHash` (`policy.txt`, `KL.bin`, `layout.txt`) + `policy = 1` (exact match) + `templateHash` | `InferenceClaim.policyCommitment` | Single `bytes32` hash binding FlashProve's public files, exact-match policy (`1`), and codec layout constants. |
| Post-EOS filler (`chainId`, `gate`, `withdrawalId`) | `InferenceClaim.context` | `InferenceClaims.actionContext(address(gate), bytes32(withdrawalId))` binds replay directly inside `claimDigest` for every model architecture, removing dependence on post-EOS causal-attention filler checks. |
| `ZkVmVerifier` (Route R1: SP1 or RISC Zero Groth16 wrap of `cp_verify`) | [`ZkVmWrappedVerifier`](../src/reference/ZkVmWrappedVerifier.sol) (`AssuranceClass.WrappedValidityProof`) | Returns `(true, AssuranceClass.WrappedValidityProof)` (`2`). Discloses zkVM + Groth16 + BN254 wrapper TCB explicitly. |
| `AttestedVerifier` (Route R2: EIP-712 service signature) | [`Eip712SignerVerifier`](../src/reference/Eip712SignerVerifier.sol) (`AssuranceClass.SignerAttested`) | Signs `claimDigest` directly as an EIP-712 `InferenceClaim` struct; returns `(true, AssuranceClass.SignerAttested)` (`5`), never conflated with a proof. |
| `MockVerifier` (local Anvil tests) | `AssuranceClass.Unverified` (`0`) | Rejected in contract code whenever bit `0` of `allowedAssuranceMask` is `0`, backing up deploy-script chain checks. |
| `SekishoGate` + `SekishoConfig` (invariants S1 to S5, negative controls) | [`ReferenceWithdrawalGate`](../src/reference/ReferenceWithdrawalGate.sol) (`IInferenceActionGate`) | Implements `settleAction`, `triggerFallback`, `claimDigestOf`, `getActionState`, `reservedBalance` solvency accounting, `configDelay` timelock, and per-action `configEpoch` isolation. |

Note on Sekisho invariant S5: Sekisho's `CONFIG_DELAY` is `7 days` and `GRACE` is `1 hour`, yet if a pending config becomes executable while a withdrawal queued `5` minutes earlier is still pending, reading live config storage during `submitVerdict` would swap `modelId` mid-flight. `ReferenceWithdrawalGate` closes that corner case by recording `uint32 configEpoch` on each queued withdrawal and reading `configs[action.configEpoch]` during settlement.

## 4. Empirical system benchmarks and external references

All external sources below support the gas, size, and latency tables in [`erc-draft.md`](./erc-draft.md) and [`docs/research-systems.md`](../docs/research-systems.md):

- FlashProve (Anthropic, pinned commit [`9e2bdd8ff5bf9c62f18263d7dac189b0400b260c`](https://github.com/anthropics/FlashProve/tree/9e2bdd8ff5bf9c62f18263d7dac189b0400b260c), [`guide/performance.md`](https://github.com/anthropics/FlashProve/blob/9e2bdd8ff5bf9c62f18263d7dac189b0400b260c/guide/performance.md)): Llama 4 Maverick (400B MoE) up to `1,024` tokens on one NVIDIA H100 80 GB GPU; `~39` minutes one-time weight commitment; `18.78 MB` (`18,780,000` bytes) average proof size; `~21` seconds single-thread C++ verification using up to `3.53 GB` RAM; `~110` prompt tokens/s at batch size `24`. Independent verifier builds: [`flashprove-wasm-verifier`](https://github.com/AbdelStark/flashprove-wasm-verifier) and [`flashprove-bend-verifier`](https://github.com/AbdelStark/flashprove-bend-verifier). Dense TinyLlama-1.1B experiments and STWO classifier circuits: [`hallmark`](https://github.com/AbdelStark/hallmark) ([PR `#190`](https://github.com/AbdelStark/hallmark/pull/190)).
- Lagrange DeepProve ([`deep-prove`](https://github.com/Lagrange-Labs/deep-prove)): Sumcheck + logup GKR polynomial IOPs; `~10.7 MiB` proof and `~7.6` minutes proving time for GPT-2 (`512` tokens), `~27 MiB` proof and `~19` minutes proving time for Gemma 3 (`512` tokens) on a 24-core, 504 GB RAM CPU host (`1.3` to `4.3` seconds native CPU verify).
- EZKL ([`ezkl`](https://github.com/zkonduit/ezkl)): Halo2 + BN254 KZG Plonk Solidity verifiers for quantized ONNX MLPs and CNNs; `~1 KB` to `3 KB` proofs; `~250,000` to `950,000` L1 verification gas depending on lookup columns and instance count.
- Succinct SP1 ([`sp1-contracts`](https://github.com/succinctlabs/sp1-contracts)): RISC-V STARK wrapped into BN254 Groth16 (`~260` bytes calldata, `~270,000` L1 gas) or Plonk (`~868` bytes calldata, `~300,000` to `400,000+` gas).
- RISC Zero ([`risc0-ethereum`](https://github.com/risc0/risc0-ethereum)): RISC-V STARK wrapped into BN254 Groth16 (`256` bytes calldata seal, `~250,000` to `350,000` L1 gas).
- Modulus Remainder ([IACR ePrint 2026/1038](https://eprint.iacr.org/2026/1038), Arsenis et al., *Scaling Intelligence: Verifiable Decision Forest Inference with Remainder*): GKR prover for decision forests (`< 54` seconds for `128` trees of height `9` across `128 x 64` features).
- Giza Orion / LuminAIR ([`luminair`](https://github.com/gizatechxyz/luminair)): Circle STARK (STWO) inference proofs verified on Starknet (`~1.5 MB` Orion academic baseline at `2^20` gates), reaching L1 via Starknet state-root finality.
- ORA `opML` ([arXiv:2401.17555](https://arxiv.org/abs/2401.17555)): Optimistic ML execution with interactive bisection fraud proofs over multi-hour or multi-day dispute windows.
- Formal verification target for proof-gated state machines: [Verity](https://github.com/lfglabs-dev/verity) (Lean 4 smart contract compiler proved down to Yul).

## 5. Five open design questions for Abdel, Gabriel, and Davide

Before opening the `ethereum/ERCs` pull request, we should align on five concrete trade-offs:

1. Single ERC versus splitting `IInferenceActionGate` into a companion ERC. `erc-draft.md` ships `IInferenceVerifier` (required), `IAsyncInferenceVerifier` (optional), and `IInferenceActionGate` (optional) in one specification so implementers get both the verification primitive and the consumer liveness/timelock pattern together. Keeping them in one ERC gives readers a complete end-to-end security model, at the cost of a slightly broader surface (`3` ERC-165 interfaces). Would ERC editors prefer `IInferenceActionGate` split into a second stacked ERC, or kept optional here?
2. Crypto-economically staked committees inside `AssuranceClass`. Currently `AssuranceClass` defines `Optimistic = 3` (bond + fraud-proof challenge window where a single honest challenger can disprove execution) and `SignerAttested = 5` (EOA, multisig, or staked operator committee signature without an active fraud-proof window). Restaked AVS committees (EigenLayer, Symbiotic) that sign claims immediately with slashable stake sit between unbonded EOA signers and fraud-provable optimistic systems. Should they remain under `SignerAttested` (because honest-majority collusion corrupts the result immediately with no pre-settlement dispute window), or get a separate `StakeAttested` enum value?
3. Canonical ERC-8004 `tag` and `response` mapping. When an ERC-8004 `validatorAddress` contract wraps `IInferenceVerifier`, `erc-draft.md` (`Backwards Compatibility`) suggests passing `claimDigest` in `responseHash` and `bytes32(uint256(assurance))` in `tag`. Davide: would ERC-8004 indexers benefit from packing `(uint8 assurance, address verifier, bytes11 policyPrefix)` into the 32-byte `tag` word instead, or should we publish a small reference `ERC8004InferenceValidator` contract alongside Sekisho?
4. Stateless commitments versus an optional append-only metadata interface. `erc-draft.md` deliberately omits a model registry to avoid ERC-7992's mutable `updateModel` rug-pull surface and circuit-specific struct fields. Offchain indexers and proof inspectors (such as Sekisho's Inspector UI, which reconstructs prompt text from `templateHash` and links `KL.bin`) still need to resolve a `bytes32 modelCommitment` or `policyCommitment` to human-readable artifacts. Should we add a minimal optional `IInferenceMetadata` view (`commitmentURI(bytes32 commitment) external view returns (string memory)`), or leave artifact discovery completely offchain?
5. Commitment-only settlement for confidential inputs and outputs. `IInferenceActionGate.settleAction(actionId, bytes output, bytes evidence)` takes raw `output` bytes so the consumer contract can branch on the decoded verdict (`VERDICT_CLEAN` vs `VERDICT_SUSPICIOUS`) and emit inspectable calldata. For privacy-preserving zkML gates where the model evaluates salted private inputs and outputs a boolean decision inside a ZK circuit, `output` can still be a 1-byte public decision (`0x01` or `0x02`) while private intermediate scores stay hidden inside the circuit witness. Are there concrete consumer cases where even the branching output must remain hidden behind a commitment (`settleActionCommitment(bytes32 actionId, bytes32 outputCommitment, bytes evidence)`), or does a 1-byte public action selector cover confidential workflows cleanly?

## 6. Fellowship of Ethereum Magicians thread starter

The copy-paste-ready Fellowship of Ethereum Magicians opening post lives in [`ethereum-magicians-post.md`](./ethereum-magicians-post.md). Copy everything under `## Post body` into a new topic under category `ERCs` on `ethereum-magicians.org` with title `ERC-TBD: Verifiable Inference and Action Gating`, then paste the assigned thread URL into `discussions-to:` in `erc-draft.md` before opening the `ethereum/ERCs` pull request.
