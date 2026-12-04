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

This specification defines a proving-system-agnostic and model-agnostic boundary for verifying offchain machine learning inference claims on Ethereum and gating contract state transitions on verified outcomes. It specifies: (1) a canonical `InferenceClaim` structure and [EIP-712](./eip-712.md) struct digest (`claimDigest`) binding `modelCommitment`, `inputCommitment`, `outputCommitment`, `policyCommitment`, and `context`; (2) a machine-readable `AssuranceClass` enumeration (`Unverified`, `ValidityProof`, `WrappedValidityProof`, `Optimistic`, `TeeAttested`, `SignerAttested`) so consumers enforce acceptable trust assumptions in contract code; and (3) a synchronous [ERC-165](./eip-165.md) verifier interface (`IInferenceVerifier`), an optional asynchronous settlement extension (`IAsyncInferenceVerifier`), and an optional consumer gate interface (`IInferenceActionGate`) with bounded proof windows, permissionless fallbacks, and epoch-isolated timelocks.

## Motivation

Contracts consuming offchain model scores without a canonical verification boundary allow operators to substitute weights, alter quantization or decoding settings, manipulate input serialization, or replay benign verdicts on adversarial actions. Existing proposals leave structural gaps for general contract gating:

- [ERC-7007](./eip-7007.md) inherits [ERC-721](./eip-721.md), omits `modelCommitment`, `policyCommitment`, and replay `context` from `verify(prompt, aigcData, proof)`, passes raw prompt and output bytes in calldata, and folds validity proofs and optimistic assertions behind one boolean.
- [ERC-8004](./eip-8004.md) coordinates agent identity, reputation, and validation (`validationResponse` logs a `0` to `100` `uint8` from `validatorAddress`) while leaving the underlying cryptographic claim check and assurance level open.
- [ERC-7992](./eip-7992.md) hardcodes SNARK `circuitHash` and `vkHash` fields, exposes a mutable `updateModel` method under active identifiers, and omits numerical policy binding, replay context, assurance disclosure, and asynchronous settlement.

Inference proof systems also span five orders of magnitude in size and latency against hard Ethereum limits:

1. Calldata gas and size caps. [EIP-2028](./eip-2028.md) prices calldata at `4` gas per zero byte and `16` gas per non-zero byte, while [EIP-7623](./eip-7623.md) sets a transaction floor of `10` gas per token (`tokens = zero_bytes + 4 * nonzero_bytes`), charging `40` gas per non-zero byte whenever execution gas sits below `24 * nonzero_bytes + 6 * zero_bytes`. With [EIP-7825](./eip-7825.md) capping per-transaction gas at `2^24 = 16,777,216` (`21,000` intrinsic gas), one transaction holds at most `418,905` non-zero calldata bytes (`409.09 KiB`). Public `devp2p` transaction gossip drops RLP transactions above `131,072` bytes (`128 KiB`), and [EIP-7934](./eip-7934.md) caps RLP execution blocks at `8,388,608` bytes (`8 MiB`).
2. Multi-megabyte native ML proofs. Pairing SNARKs occupy `256 B` to `2 KiB`, whereas native sumcheck and GKR transformer provers emit `10 MiB` to `27 MiB` transcripts. An `18,780,000`-byte (`18.78 MB`) LLM sumcheck proof requires `187,800,000` gas at the all-zero EIP-7623 floor (`11.19x` EIP-7825) and `751,200,000` gas if non-zero (`44.78x`), ruling out direct L1 calldata verification.
3. Ephemeral blobs. [EIP-4844](./eip-4844.md) and [EIP-7594](./eip-7594.md) carry `4,096` field elements per blob (`131,072` B gross, `126,976` B at `31` B/element, up to `6` blobs/tx) and prune sidecars after `4,096` epochs (`1,572,864` s, or `18.20` days). `BLOBHASH` (`0x49`) exposes only a 32-byte versioned hash, and evaluating all `4,096` elements via the KZG point evaluation precompile (`0x0a`, `50,000` gas/call) would cost `204,800,000` gas (`12.21x` EIP-7825). Blobs therefore serve optimistic bisection data availability or batched KZG-to-SNARK equivalence, never direct EVM loops.
4. Proving latency and censorship. Proving or zkVM-wrapping billion-parameter models takes tens of seconds to GPU-hours against `12`-second slots, and offchain provers can stall, requiring two-step queue-then-settle state machines with permissionless fallbacks.

## Specification

The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "NOT RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174). The complete normative Solidity types, library, and interfaces live in [VerifiableInference.sol](../src/VerifiableInference.sol).

### Enumerations

ABI-encoded as `uint8`, compliant contracts MUST use three enumerations:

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

`InferenceClaim` is an ordered tuple of five `bytes32` commitments: `(bytes32 modelCommitment, bytes32 inputCommitment, bytes32 outputCommitment, bytes32 policyCommitment, bytes32 context)`, covering model weights/architecture, canonical serialized inputs, canonical serialized outputs, numerical quantization/decoding policy, and domain replay scope. `claimDigest` MUST equal its EIP-712 `hashStruct`:

```text
INFERENCE_CLAIM_TYPEHASH = keccak256("InferenceClaim(bytes32 modelCommitment,bytes32 inputCommitment,bytes32 outputCommitment,bytes32 policyCommitment,bytes32 context)")
                         = 0x73d1bbebd7da8c2dd4802331c51ea06695dadc30ba44a5e548f80e4c6e8082de
claimDigest = keccak256(abi.encode(INFERENCE_CLAIM_TYPEHASH, modelCommitment, inputCommitment, outputCommitment, policyCommitment, context))

ACTION_CONTEXT_TYPEHASH  = keccak256("InferenceActionContext(uint256 chainId,address consumer,bytes32 actionId)")
                         = 0x015b102bd856f6d3a94667ac45a2c60699ccf5663753c43a4cd05e57395bfb31
actionContext(consumer, actionId) = keccak256(abi.encode(ACTION_CONTEXT_TYPEHASH, block.chainid, consumer, actionId))
```

Single-use action-bound claims MUST use a non-zero `context` binding `block.chainid`, `consumer`, and `actionId` (and SHOULD use `actionContext`). Reusable content-addressed claims over immutable inputs MUST set `context = bytes32(0)`; stateful per-action gates MUST require a non-zero `context` (or enforce `(inputCommitment, outputCommitment)` uniqueness in storage).

Verifiers over prime scalar fields `F_r` with `r < 2^256` (including BN254 via [EIP-196](./eip-196.md) and [EIP-197](./eip-197.md) and BLS12-381 via [EIP-2537](./eip-2537.md)) MUST NOT reduce `uint256(claimDigest) mod r` unchecked. They MUST either decompose `claimDigest` into canonical limbs `< r` (`hi = uint256(claimDigest) >> 128`, `lo = uint256(claimDigest) & ((1 << 128) - 1)` for `r > 2^128`) while checking `limb < r`, or commit `claimDigest` inside a hashed public-values journal retaining at least `253` bits of preimage resistance.

### Core synchronous verifier (`IInferenceVerifier`, `0x3479cc03`)

Every compliant verifier MUST implement ERC-165 (`0x01ffc9a7`) and `IInferenceVerifier` (`0x3479cc03`):

```text
function verifyInference(bytes32 claimDigest, bytes calldata evidence) external view returns (bool valid, AssuranceClass assurance);
function supportedAssuranceClasses() external view returns (uint8 mask);
```

1. `verifyInference` MUST be `view` or `pure` (`STATICCALL`-safe). On failure it MUST return `(false, AssuranceClass.Unverified)` or revert.
2. Production verifiers MUST NOT return `valid == true` with `AssuranceClass.Unverified`, and bit `0` of `supportedAssuranceClasses()` MUST be `0`.
3. EIP-712 `SignerAttested` (and `TeeAttested`) verifiers SHOULD verify signatures over `\x19\x01 || domainSeparator || claimDigest` (binding `chainId` and `verifyingContract = address(this)`), MUST enforce the [EIP-2](./eip-2.md) lower-half `s` bound (`uint256(s) <= 0x7FFFFFFFFFFFFFFFFFFFFFFFFFFFFFFF5D576E7357A4501DDFE92F46681B20A0`), and SHOULD support [ERC-1271](./eip-1271.md) contract signers.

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
2. `settleAction` MUST be permissionless, reconstruct `outputCommitment` from `output` and `claimDigest` from the snapshotted `configEpoch`, key replay on `actionId` or `claimDigest` (never `keccak256(evidence)`), and revert with `ActionNotPending`, `ProofWindowExpired`, `InvalidInferenceVerification`, or `DisallowedAssuranceClass` (always clearing bit `0`, `Unverified`) when violated.
3. Once `block.timestamp > deadline` while `Pending`, `triggerFallback` MUST let any caller execute a deterministic fallback without a proof.
4. Configuration updates MUST enforce a non-zero timelock (`configDelay > 0`) and increment `configEpoch` so queued actions remain bound to their original epoch.

## Rationale

### Claim granularity, EIP-712 hashing, and scalar field bounds

Splitting `inputCommitment` from `outputCommitment` supports both tensor classifiers and token-buffer language models while letting consumers store one 32-byte `inputCommitment` at queue time before the model output exists. Mandatory `policyCommitment` pins IEEE 754 rounding, fixed-point scales, lookup tolerances, or greedy exact-match decoding rules so non-associative GPU reductions cannot flip outputs on identical weights and inputs. Hashing five `bytes32` words with `INFERENCE_CLAIM_TYPEHASH` (`192` B = `66` gas `KECCAK256`; `actionContext` hashes `128` B = `54` gas) equals EIP-712 `hashStruct`, so hardware wallets and enclaves sign `claimDigest` directly with named fields.

A uniform 256-bit `keccak256` digest exceeds the BN254 scalar modulus (`r = 21888242871839275222246405745257275088548364400416034343698204186575808495617`, `~2^253.60`) with probability `81.10%` (`1 - r / 2^256`) and exceeds BLS12-381 `r` (`0x73eda753299d7d483339d80809a1d80553bda402fffe5bfeffffffff00000001`, `~2^254.86`) with probability `54.72%`. Passing two 128-bit limbs via `toFieldLimbs128` keeps `bytes32 claimDigest` proof-system-agnostic at an added BN254 Groth16 cost of one `ecMul` (`6,000` gas) plus one `ecAdd` (`150` gas) = `6,150` gas under [EIP-1108](./eip-1108.md). Small quantized Halo2-KZG tensor classifiers also avoid in-circuit `keccak256` (`~15,000` rows/hash) by passing `abi.encode(claim, publicInputElements, publicOutputElements, snarkProof)` in `evidence`: the Solidity adapter checks `hashClaim(claim) == claimDigest` and pinned `(modelCommitment, policyCommitment)`, hashes the field elements onchain against `(inputCommitment, outputCommitment)`, and passes native field elements (plus `toFieldLimbs128(claim.context)`) to the SNARK verifier.

### Assurance separation and two-layer settlement costs

Returning `AssuranceClass` atomically from `verifyInference` exposes trusted-computing-base differences in contract logic: `WrappedValidityProof` adds C++/Rust-to-RISC-V guest equivalence, zkVM constraints, and outer SNARK setup/BN254 assumptions on top of the inner verifier (`ValidityProof`), while `TeeAttested` relies on enclave hardware roots (verifiable at `6,900` gas for secp256r1 via [EIP-7951](./eip-7951.md) at `0x100`) and `SignerAttested` relies on key-holder honesty.

Table 1 gives L1 gas bounds (`100%` non-zero payload bytes, `tokens = 4 * N`, `txGas = 21,000 + max(4 * tokens + exec, 10 * tokens)` before outer ABI framing) under EIP-2028, EIP-7623, EIP-7825, and [EIP-7935](./eip-7935.md) (`60,000,000` default block gas limit):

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

Invoking `verifyInference` via `STATICCALL` prevents verifier reentrancy while keeping succinct routes stateless. Layering `IAsyncInferenceVerifier` underneath `verifyInference` (via `SLOAD` on empty `evidence` or `416`-byte ABI-encoded Merkle batch witnesses at `(3 + 10) * 32` bytes for `1,024`-claim trees) lets one consumer support both `256`-byte Groth16 proofs and multi-megabyte async-settled proofs without code changes.

## Backwards Compatibility

This proposal defines new ERC-165 identifiers (`0x3479cc03`, `0x5f497785`, `0x3aa454ab`) with no breaking changes. `InferenceClaims.hashClaim` produces standard EIP-712 `hashStruct` digests compatible with ERC-1271 wallets. View callers MAY pair `IInferenceVerifier` with [ERC-3668](./eip-3668.md) offchain lookups. ERC-7007 tokens can delegate `verify` to `IInferenceVerifier` using pinned model/policy commitments. [ERC-7579](./eip-7579.md) account hooks and validators can implement `IInferenceActionGate` to screen executions, and ERC-8004 `validatorAddress` modules can verify claims via `IInferenceVerifier` before recording `claimDigest` in `responseHash` and `bytes32(uint256(assurance))` in `tag`.

## Reference Implementation

Modular Solidity reference contracts compiling under Solidity `0.8.20` through `0.8.28` live in [ZkVmWrappedVerifier.sol](../src/reference/ZkVmWrappedVerifier.sol), [Eip712SignerVerifier.sol](../src/reference/Eip712SignerVerifier.sol), [AsyncSettlementVerifier.sol](../src/reference/AsyncSettlementVerifier.sol) (bonded optimistic assertions plus Merkle-batched validity proofs), and [ReferenceWithdrawalGate.sol](../src/reference/ReferenceWithdrawalGate.sol) (an ETH withdrawal gate with `reservedBalance` solvency accounting, assurance bitmask checks, `minReviewPeriod` fallback protection, and epoch-isolated `configDelay` governance).

Canonical conformance constants and test vector:

- Interface IDs: `IInferenceVerifier = 0x3479cc03`, `IAsyncInferenceVerifier = 0x5f497785`, `IInferenceActionGate = 0x3aa454ab`.
- For `modelCommitment = bytes32(uint256(1))`, `inputCommitment = bytes32(uint256(2))`, `outputCommitment = bytes32(uint256(3))`, `policyCommitment = bytes32(uint256(4))`, and `context = bytes32(0)`, `hashClaim` equals `0x17a7b7af8c89505f5ab74c6233a7fc4d862ac9df4fa5e6986bb7d7caf56b6852` (`hi = 0x17a7b7af8c89505f5ab74c6233a7fc4d`, `lo = 0x862ac9df4fa5e6986bb7d7caf56b6852`).

## Security Considerations

- Soundness versus model accuracy. A verified `InferenceClaim` proves execution fidelity on committed inputs and weights; it does not prove statistical recall or feature completeness. When weights are public, adaptive attackers can search inputs offline until finding an adversarial bypass, so value-bearing gates SHOULD combine verified inference with rate limits, reserved-balance caps, or human review locks.
- Bytecode trust and assurance spoofing. `STATICCALL` blocks state mutation, yet cannot inspect whether callee bytecode actually ran pairings or returned `(true, AssuranceClass.ValidityProof)` unconditionally. Governance MUST audit `verifier` bytecode before activation, clear bit `0` (`Unverified`), enforce `configDelay > 0`, and isolate pending actions by `configEpoch`.
- Field aliasing and proof malleability. Unchecked `uint256` SNARK inputs allow `d` and `d + r` (`< 2^256`) to alias modulo `r`; verifiers MUST enforce `limb < r`. Because sumcheck transcripts and unnormalized encodings admit malleable padding bytes, consumers MUST track replay by `actionId` status or `claimDigest`, never `keccak256(evidence)`.
- Input canonicality, solvency, and late fallbacks. Consumers MUST snapshot canonical tensor or token-ID commitments at queue time to prevent intra-block balance drift and subword tokenization ambiguity, reserve queued liabilities (`reservedBalance`) so fast-path payouts cannot render locked actions insolvent, and bound fallback review locks by `max(queuedAt + lockPeriod, block.timestamp + minReviewPeriod)` so delayed `triggerFallback` calls cannot compress human review windows.
- Weight setup, privacy, and blob pruning. Multi-hundred-billion-parameter weight commitments only amortize across fixed `modelCommitment` epochs; calldata and blob payloads expose raw inputs/outputs unless commitments include offchain blinding salts; and blob-backed dispute games MUST resolve well inside `4,096` epochs (`18.20` days) before sidecar pruning.

## Copyright

Copyright and related rights waived via [CC0](../LICENSE.md).
