---
eip: TBD
title: Verifiable Inference and Action Gating
description: Claim binding, assurance classes, and settlement interfaces for contracts acting on offchain model inference
author: Abdelhamid Bakhta (@AbdelStark)
discussions-to: https://ethereum-magicians.org/t/erc-tbd-verifiable-inference-and-action-gating/27000
status: Draft
type: Standards Track
category: ERC
created: 2026-12-03
requires: 165, 712
---

## Abstract

This specification defines a verification boundary for offchain machine learning inference claims on Ethereum and a state-machine pattern for contracts acting on verified results, independent of the model architecture and proving system. It introduces a canonical `InferenceClaim` struct with an [EIP-712](./eip-712.md) struct digest (`claimDigest`) binding `modelCommitment`, `inputCommitment`, `outputCommitment`, `policyCommitment`, and `context`, alongside a machine-readable `AssuranceClass` enum (`Unverified`, `ValidityProof`, `WrappedValidityProof`, `Optimistic`, `TeeAttested`, `SignerAttested`) so contracts can enforce trust assumptions onchain. On top of those types, it defines a synchronous [ERC-165](./eip-165.md) verifier interface (`IInferenceVerifier`), an optional asynchronous settlement extension (`IAsyncInferenceVerifier`), and an optional action-gating interface (`IInferenceActionGate`) with bounded proof windows, permissionless fallbacks, and epoch-isolated config timelocks.

## Motivation

When a contract consumes offchain model scores without a canonical verification boundary, operators can swap model weights, alter quantization or decoding settings, change input serialization, or replay an old verdict against a new action. Existing proposals leave gaps for general contract gating:

- [ERC-7007](./eip-7007.md) inherits [ERC-721](./eip-721.md) and targets NFT content. Its `verify(prompt, aigcData, proof)` signature omits `modelCommitment`, `policyCommitment`, and replay `context`, passes raw prompt and output bytes in calldata, and hides validity proofs and optimistic assertions behind one boolean.
- Agent coordination sits in [ERC-8004](./eip-8004.md), where `validationResponse` logs a `0` to `100` `uint8` score from `validatorAddress` while leaving the underlying cryptographic check and assurance level unspecified.
- For direct model verification, [ERC-7992](./eip-7992.md) hardcodes SNARK `circuitHash` and `vkHash` fields, allows mutable `updateModel` overwrites under active identifiers, and omits numerical policy binding, replay context, assurance disclosure, and asynchronous settlement.

Inference proof systems also span five orders of magnitude in proof size and proving latency against hard Ethereum limits:

1. Calldata faces tight gas and size caps. [EIP-2028](./eip-2028.md) prices calldata at `4` gas per zero byte and `16` gas per non-zero byte. [EIP-7623](./eip-7623.md) sets a transaction floor of `10` gas per token (`tokens = zero_bytes + 4 * nonzero_bytes`), charging `40` gas per non-zero byte whenever execution gas sits below `24 * nonzero_bytes + 6 * zero_bytes`. Paired with [EIP-7825](./eip-7825.md)'s `2^24 = 16,777,216` per-transaction gas cap (`21,000` intrinsic gas), one transaction holds at most `418,905` non-zero calldata bytes (`409.09 KiB`). Public `devp2p` transaction gossip already drops RLP transactions above `131,072` bytes (`128 KiB`), and [EIP-7934](./eip-7934.md) caps RLP execution blocks at `8,388,608` bytes (`8 MiB`).
2. Native ML proofs can exceed those caps by an order of magnitude. Pairing SNARKs occupy `256 B` to `2 KiB`, while native sumcheck and GKR transformer provers emit `10 MiB` to `27 MiB` transcripts. An `18,780,000`-byte (`18.78 MB`) LLM sumcheck proof requires `187,800,000` gas at the all-zero EIP-7623 floor (`11.19x` EIP-7825) and `751,200,000` gas if non-zero (`44.78x`), ruling out direct L1 calldata verification.
3. Blobs under [EIP-4844](./eip-4844.md) and [EIP-7594](./eip-7594.md) are ephemeral and expensive to inspect in the EVM. One blob carries `4,096` field elements (`131,072` B gross, `126,976` B at `31` B/element, up to `6` blobs/tx) and prunes after `4,096` epochs (`1,572,864` s, or `18.20` days). `BLOBHASH` (`0x49`) exposes only a 32-byte versioned hash, and evaluating all `4,096` elements through the KZG point evaluation precompile (`0x0a`, `50,000` gas/call) would cost `204,800,000` gas (`12.21x` EIP-7825). Blobs fit optimistic bisection data availability or batched KZG-to-SNARK equivalence, not direct EVM verification loops.
4. Proving billion-parameter models directly or inside a zkVM wrapper takes tens of seconds to GPU-hours against `12`-second slots. Offchain provers can also stall or censor requests, so contracts gating value need two-step queue-then-settle state machines with permissionless fallbacks.

## Specification

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "NOT RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174). The complete normative Solidity types, library, and interfaces live in [VerifiableInference.sol](../src/VerifiableInference.sol).

### Enumerations

Compliant contracts MUST use three enumerations, each ABI-encoded as `uint8`:

| `AssuranceClass` | Value | Guarantee established |
| :--- | ---: | :--- |
| `Unverified` | `0` | None; reserved for failed checks, unset records, and local test mocks. |
| `ValidityProof` | `1` | Direct mathematical validity proof of model evaluation under circuit assumptions. |
| `WrappedValidityProof` | `2` | Validity proof of an outer zkVM or recursion circuit running an inner inference verifier. |
| `Optimistic` | `3` | Bonded assertion finalized after an unchallenged fraud-proof dispute window. |
| `TeeAttested` | `4` | Hardware enclave signature backed by a verified measurement and attestation quote. |
| `SignerAttested` | `5` | Signature from an authorized EOA, multisig, or staked operator committee. |

In `uint8` bitmasks, bit `c` (`uint8(1) << c`) denotes `AssuranceClass(c)`. Alongside `AssuranceClass`:

- `SettlementStatus`: `None (0)`, `Pending (1)`, `Disputed (2)`, `Settled (3)`.
- `ActionStatus`: `None (0)`, `Pending (1)`, `SettledByProof (2)`, `FallbackTriggered (3)`, `Cancelled (4)`.

### Canonical claim structure, digest, and field encoding

`InferenceClaim` is an ordered tuple of five `bytes32` commitments: `(bytes32 modelCommitment, bytes32 inputCommitment, bytes32 outputCommitment, bytes32 policyCommitment, bytes32 context)`. They bind model weights and architecture, canonical serialized inputs, canonical serialized outputs, numerical quantization or decoding policy, and domain replay scope. `claimDigest` MUST equal its EIP-712 `hashStruct`:

```text
INFERENCE_CLAIM_TYPEHASH = keccak256("InferenceClaim(bytes32 modelCommitment,bytes32 inputCommitment,bytes32 outputCommitment,bytes32 policyCommitment,bytes32 context)")
                         = 0x73d1bbebd7da8c2dd4802331c51ea06695dadc30ba44a5e548f80e4c6e8082de
claimDigest = keccak256(abi.encode(INFERENCE_CLAIM_TYPEHASH, modelCommitment, inputCommitment, outputCommitment, policyCommitment, context))

ACTION_CONTEXT_TYPEHASH  = keccak256("InferenceActionContext(uint256 chainId,address consumer,bytes32 actionId)")
                         = 0x015b102bd856f6d3a94667ac45a2c60699ccf5663753c43a4cd05e57395bfb31
actionContext(consumer, actionId) = keccak256(abi.encode(ACTION_CONTEXT_TYPEHASH, block.chainid, consumer, actionId))
```

Single-use action-bound claims MUST use a non-zero `context` binding `block.chainid`, `consumer`, and `actionId`, and SHOULD compute it with `actionContext`. Reusable content-addressed claims over immutable inputs MUST set `context = bytes32(0)`. Stateful per-action gates MUST require a non-zero `context`, or else enforce `(inputCommitment, outputCommitment)` uniqueness in storage.

Verifiers over prime scalar fields `F_r` with `r < 2^256` (including BN254 via [EIP-196](./eip-196.md) and [EIP-197](./eip-197.md), and BLS12-381 via [EIP-2537](./eip-2537.md)) MUST NOT reduce `uint256(claimDigest) mod r` unchecked. They MUST either split `claimDigest` into canonical limbs `< r` (`hi = uint256(claimDigest) >> 128`, `lo = uint256(claimDigest) & ((1 << 128) - 1)` for `r > 2^128`) while checking `limb < r`, or commit `claimDigest` inside a hashed public-values journal retaining at least `253` bits of preimage resistance.

### Core synchronous verifier (`IInferenceVerifier`, `0x3479cc03`)

Every compliant verifier MUST implement ERC-165 (`0x01ffc9a7`) and `IInferenceVerifier` (`0x3479cc03`):

```text
function verifyInference(bytes32 claimDigest, bytes calldata evidence) external view returns (bool valid, AssuranceClass assurance);
function supportedAssuranceClasses() external view returns (uint8 mask);
```

1. `verifyInference` MUST be `view` or `pure` (`STATICCALL`-safe). On failure it MUST return `(false, AssuranceClass.Unverified)` or revert.
2. Production verifiers MUST NOT return `valid == true` with `AssuranceClass.Unverified`, and bit `0` of `supportedAssuranceClasses()` MUST be `0`.
3. EIP-712 `SignerAttested` and `TeeAttested` verifiers SHOULD verify signatures over `\x19\x01 || domainSeparator || claimDigest` (binding `chainId` and `verifyingContract = address(this)`), MUST enforce the [EIP-2](./eip-2.md) lower-half `s` bound (`uint256(s) <= 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0`), and SHOULD support [ERC-1271](./eip-1271.md) contract signers.

### Optional asynchronous verifier (`IAsyncInferenceVerifier`, `0x5f497785`)

Multi-transaction, batch-aggregated, blob-backed, or challenge-window verifiers MAY implement `IAsyncInferenceVerifier` (`0x5f497785`), inheriting `IInferenceVerifier`:

```text
error DirectInitiationUnsupported();
event InferenceSettlementInitiated(bytes32 indexed claimDigest, AssuranceClass indexed targetAssurance, uint64 resolvesAt, bytes32 settlementRef);
event InferenceClaimSettled(bytes32 indexed claimDigest, AssuranceClass indexed assurance, bytes32 settlementRef);
event InferenceClaimDisputed(bytes32 indexed claimDigest, address indexed challenger, bytes32 reasonRef);
function initiateSettlement(bytes32 claimDigest, bytes calldata payload) external payable returns (bytes32 settlementRef, uint64 resolvesAt);
function getSettlementStatus(bytes32 claimDigest, bytes calldata evidence) external view returns (SettlementStatus status, AssuranceClass assurance, uint64 finalizedAt);
```

1. `supportsInterface` MUST return `true` for `0x01ffc9a7`, `0x3479cc03`, and `0x5f497785`.
2. `verifyInference` MUST NOT return `valid == true` while status is `None`, `Pending`, or `Disputed`. Once `Settled`, `getSettlementStatus` MUST return `(SettlementStatus.Settled, assurance, finalizedAt)` and `verifyInference` MUST return `(true, assurance)`.
3. Offchain batch aggregators MAY revert in `initiateSettlement` with `DirectInitiationUnsupported()`, emit `InferenceClaimSettled(bytes32(0), assurance, batchRoot)` upon batch verification, and verify Merkle witnesses in `evidence`.
4. Optimistic verifiers MUST enforce `resolvesAt > block.timestamp` at initiation, and blob-backed dispute horizons MUST finish strictly below `4,096` epochs (`1,572,864` s) from blob inclusion.

### Optional proof-gated consumer (`IInferenceActionGate`, `0x3aa454ab`)

Contracts gating state transitions on verified claims MAY implement `IInferenceActionGate` (`0x3aa454ab`):

```text
error ActionNotFound(bytes32 actionId);
error ActionNotPending(bytes32 actionId, ActionStatus currentStatus);
error ProofWindowExpired(bytes32 actionId, uint64 deadline, uint64 currentTimestamp);
error ProofWindowNotExpired(bytes32 actionId, uint64 deadline, uint64 currentTimestamp);
error InvalidInferenceVerification(bytes32 claimDigest);
error DisallowedAssuranceClass(AssuranceClass actual, uint8 allowedMask);
error InvalidAssuranceMask(uint8 mask);
error InvalidVerifierContract(address verifier);
error ConfigTimelockNotElapsed(uint64 activatesAt, uint64 currentTimestamp);

event InferenceActionQueued(bytes32 indexed actionId, uint32 indexed configEpoch, bytes32 inputCommitment, uint64 deadline);
event InferenceActionSettled(bytes32 indexed actionId, bytes32 indexed claimDigest, bytes32 outputCommitment, AssuranceClass assurance);
event InferenceActionFallback(bytes32 indexed actionId, uint64 triggeredAt);
event InferenceGateConfigProposed(
    uint32 indexed nextEpoch, address indexed verifier, bytes32 modelCommitment,
    bytes32 policyCommitment, uint8 allowedAssuranceMask, uint64 gracePeriod, uint64 activatesAt
);
event InferenceGateConfigApplied(
    uint32 indexed epoch, address indexed verifier, bytes32 modelCommitment,
    bytes32 policyCommitment, uint8 allowedAssuranceMask, uint64 gracePeriod
);

function settleAction(bytes32 actionId, bytes calldata output, bytes calldata evidence) external;
function triggerFallback(bytes32 actionId) external;
function claimDigestOf(bytes32 actionId, bytes calldata output) external view returns (bytes32);
function getActionState(bytes32 actionId)
    external view returns (ActionStatus status, uint32 configEpoch, bytes32 inputCommitment, uint64 deadline);
```

1. Queueing MUST snapshot `inputCommitment` from onchain state (or a verified state root), `deadline = queuedAt + gracePeriod` (`gracePeriod > 0`), and the active `configEpoch`.
2. `settleAction` MUST be permissionless, reconstruct `outputCommitment` from `output` and `claimDigest` from the snapshotted `configEpoch`, and track replay by `actionId` or `claimDigest` rather than `keccak256(evidence)`. On failure it MUST revert with `ActionNotPending`, `ProofWindowExpired`, `InvalidInferenceVerification`, or `DisallowedAssuranceClass` (always clearing bit `0`, `Unverified`).
3. Once `block.timestamp > deadline` while `Pending`, `triggerFallback` MUST let any caller execute a deterministic fallback without a proof.
4. Configuration updates MUST enforce a non-zero timelock (`configDelay > 0`) and increment `configEpoch` so queued actions remain bound to their original epoch.

## Rationale

### Claim granularity, EIP-712 hashing, and scalar field bounds

Separating `inputCommitment` from `outputCommitment` supports both tensor classifiers and token-buffer language models. It also lets a consumer store one 32-byte `inputCommitment` at queue time, before any model output exists. Requiring `policyCommitment` pins IEEE 754 rounding, fixed-point scales, lookup tolerances, or greedy exact-match decoding rules so non-associative GPU reductions cannot flip verdicts for the same weights and inputs. Hashing the five `bytes32` words with `INFERENCE_CLAIM_TYPEHASH` (`192` B, `66` gas `KECCAK256`; `actionContext` hashes `128` B for `54` gas) equals EIP-712 `hashStruct` directly, so hardware wallets and enclaves can sign named fields without double-hashing.

A uniform 256-bit `keccak256` digest exceeds the BN254 scalar modulus (`r = 21888242871839275222246405745257275088548364400416034343698204186575808495617`, `~2^253.60`) with probability `81.10%` (`1 - r / 2^256`), and exceeds BLS12-381 `r` (`0x73eda753299d7d483339d80809a1d80553bda402fffe5bfeffffffff00000001`, `~2^254.86`) with probability `54.72%`. Passing two 128-bit limbs through `toFieldLimbs128` keeps `bytes32 claimDigest` proof-system-agnostic. On BN254 Groth16, the extra public input adds one `ecMul` (`6,000` gas) and one `ecAdd` (`150` gas), totaling `6,150` gas under [EIP-1108](./eip-1108.md).

Small quantized Halo2-KZG tensor classifiers can still skip in-circuit `keccak256` (`~15,000` rows per hash) by passing `abi.encode(claim, publicInputElements, publicOutputElements, snarkProof)` inside `evidence`. The Solidity adapter checks `hashClaim(claim) == claimDigest` along with the pinned `(modelCommitment, policyCommitment)`, hashes the field elements onchain against `(inputCommitment, outputCommitment)`, and passes native field elements plus `toFieldLimbs128(claim.context)` to the SNARK verifier.

### Assurance separation and two-layer settlement costs

Returning `AssuranceClass` alongside `valid` makes trusted-computing-base differences explicit in contract code. `WrappedValidityProof` adds C++ or Rust guest cross-compilation equivalence, zkVM ISA soundness, and outer SNARK setup and BN254 assumptions on top of the inner verifier (`ValidityProof`). `TeeAttested` depends on enclave hardware roots (verifiable at `6,900` gas for secp256r1 via [EIP-7951](./eip-7951.md) at `0x100`), while `SignerAttested` depends on key-holder honesty.

Under EIP-2028, EIP-7623, EIP-7825, and [EIP-7935](./eip-7935.md) (`60,000,000` default block gas limit), L1 gas bounds for `100%` non-zero payloads (`tokens = 4 * N`, `txGas = 21,000 + max(4 * tokens + exec, 10 * tokens)` before outer ABI framing) break down as follows:

| Payload or route | Bytes (`N`) | EIP-2028 gas | EIP-7623 floor | Typical `exec` gas | Total L1 tx gas | Synchronous L1 calldata viable? |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| EIP-712 `SignerAttested` / `TeeAttested` | `65` | `1,040` | `2,600` | `8,000 - 30,000` | `30,040 - 52,040` | Yes (`SignerAttested` / `TeeAttested`) |
| BN254 Groth16 (`ValidityProof` / `WrappedValidityProof`) | `256` | `4,096` | `10,240` | `195,000 - 325,000` | `220,096 - 350,096` | Yes (`k = 4` pairing costs `181,000` gas) |
| BN254 Plonk / Halo2-KZG (`ValidityProof`) | `1,024` | `16,384` | `40,960` | `290,000 - 900,000` | `327,384 - 937,384` | Yes (`exec >= 24,576`, EIP-2028 applies) |
| Small transparent STARK | `32,768` | `524,288` | `1,310,720` | `1,200,000 - 3,000,000` | `1,745,288 - 3,545,288` | Borderline per single claim |
| Mempool-ceiling STARK (`128 KiB` `txMaxSize`) | `131,072` | `2,097,152` | `5,242,880` | `2,500,000 - 5,000,000` | `5,263,880 - 7,118,152` | Batch amortization only |
| `1 MiB` GKR or STARK transcript | `1,048,576` | `16,777,216` | `41,943,040` | N/A | Exceeds `16,777,216` cap (`2.50x`) | No; wrapper or `IAsyncInferenceVerifier` |
| `10 MiB` LLM sumcheck proof | `10,485,760` | `167,772,160` | `419,430,400` | N/A | Exceeds `16,777,216` cap (`25.00x`) | No; wrapper or `IAsyncInferenceVerifier` |
| `18.78 MB` LLM sumcheck proof | `18,780,000` | `300,480,000` | `751,200,000` | N/A | Exceeds `16,777,216` cap (`44.78x`) | No; wrapper or `IAsyncInferenceVerifier` |

Running `verifyInference` over `STATICCALL` prevents verifier reentrancy while keeping succinct routes stateless. Layering `IAsyncInferenceVerifier` behind `verifyInference` lets one consumer handle both `256`-byte Groth16 proofs and multi-megabyte async-settled proofs without code changes. Settled claims verify either via a single `SLOAD` on empty `evidence`, or via `416`-byte ABI-encoded Merkle batch witnesses (`(3 + 10) * 32` bytes for `1,024`-claim trees).

## Backwards Compatibility

This proposal defines new ERC-165 identifiers (`0x3479cc03`, `0x5f497785`, `0x3aa454ab`) and introduces no breaking changes. `InferenceClaims.hashClaim` produces standard EIP-712 `hashStruct` digests that work with ERC-1271 wallets. View callers MAY pair `IInferenceVerifier` with [ERC-3668](./eip-3668.md) offchain lookups. Existing protocols can integrate directly: ERC-7007 tokens can delegate `verify` to `IInferenceVerifier` with pinned model and policy commitments, [ERC-7579](./eip-7579.md) account hooks and validators can implement `IInferenceActionGate` to screen executions, and ERC-8004 `validatorAddress` modules can call `IInferenceVerifier` before writing `claimDigest` to `responseHash` and `bytes32(uint256(assurance))` to `tag`.

## Reference Implementation

Modular reference contracts compiling under Solidity `0.8.20` through `0.8.28` accompany this specification: [ZkVmWrappedVerifier.sol](../src/reference/ZkVmWrappedVerifier.sol) for wrapped zkVM Groth16 proofs, [Eip712SignerVerifier.sol](../src/reference/Eip712SignerVerifier.sol) for EIP-712 and ERC-1271 attestations, and [AsyncSettlementVerifier.sol](../src/reference/AsyncSettlementVerifier.sol) for bonded optimistic assertions and Merkle-batched validity proofs. On the consumer side, [ReferenceWithdrawalGate.sol](../src/reference/ReferenceWithdrawalGate.sol) implements an ETH withdrawal gate with `reservedBalance` solvency accounting, assurance bitmask checks, `minReviewPeriod` fallback protection, and epoch-isolated `configDelay` governance.

Canonical conformance constants and test vector:

- Interface IDs: `IInferenceVerifier = 0x3479cc03`, `IAsyncInferenceVerifier = 0x5f497785`, `IInferenceActionGate = 0x3aa454ab`.
- For `modelCommitment = bytes32(uint256(1))`, `inputCommitment = bytes32(uint256(2))`, `outputCommitment = bytes32(uint256(3))`, `policyCommitment = bytes32(uint256(4))`, and `context = bytes32(0)`, `hashClaim` equals `0x17a7b7af8c89505f5ab74c6233a7fc4d862ac9df4fa5e6986bb7d7caf56b6852` (`hi = 0x17a7b7af8c89505f5ab74c6233a7fc4d`, `lo = 0x862ac9df4fa5e6986bb7d7caf56b6852`).

## Security Considerations

### Soundness versus model accuracy

A verified `InferenceClaim` establishes execution fidelity on committed weights, inputs, and policy; it does not prove statistical recall or feature completeness. When weights are public, an attacker can search candidate inputs offline until finding an adversarial bypass. Value-bearing gates SHOULD combine verified inference with rate limits, reserved-balance caps, or human review locks.

### Bytecode trust and assurance spoofing

`STATICCALL` blocks state mutation, but it cannot tell whether a verifier contract ran real pairings or unconditionally returned `(true, AssuranceClass.ValidityProof)`. Governance MUST audit `verifier` bytecode before activation, keep bit `0` (`Unverified`) cleared in the assurance mask, enforce `configDelay > 0`, and isolate pending actions by `configEpoch`.

### Field aliasing and proof malleability

Unchecked `uint256` SNARK inputs allow `d` and `d + r` (`< 2^256`) to alias modulo `r`, so verifiers MUST enforce `limb < r`. Because sumcheck transcripts and unnormalized encodings can carry malleable padding bytes, consumers MUST key replay protection on `actionId` status or `claimDigest`, not on `keccak256(evidence)`.

### Input canonicality, solvency, and late fallbacks

Consumers MUST snapshot canonical tensor or token-ID commitments at queue time so intra-block balance drift and subword tokenization quirks cannot alter what gets evaluated. Vault-style gates MUST also reserve queued liabilities (`reservedBalance`) so fast-path payouts cannot leave locked actions insolvent, and bound fallback review locks by `max(queuedAt + lockPeriod, block.timestamp + minReviewPeriod)` so delayed `triggerFallback` calls cannot shrink human review windows.

### Weight setup, privacy, and blob pruning

Multi-hundred-billion-parameter weight commitments only amortize across fixed `modelCommitment` epochs. Calldata and blob payloads expose raw inputs and outputs unless commitments include offchain blinding salts. Any blob-backed dispute game MUST resolve well inside `4,096` epochs (`18.20` days), before sidecar pruning.

## Copyright

Copyright and related rights waived via [CC0](../LICENSE.md).
