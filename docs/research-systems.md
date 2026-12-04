# Sekisho systems and EVM proof-mechanics research

Date: 3 December 2026. Scope: systems extraction from Sekisho (`SPEC.md`, `PRD.md`, `ARCHITECTURE.md`, `ROADMAP.md`, `S1`, `S2`) and quantitative Ethereum mainnet gas, byte-size, blob, and precompile mechanics for a proving-system-agnostic Draft ERC on verifiable inference and proof-gated contract actions.

## 1. Architectural extraction: Sekisho vs universal ERC

Sekisho gates withdrawals on a mock L1 rollup bridge (`MockRollupBridge`, `SekishoGate`) using a single-token classification verdict from Llama 4 Maverick proved with FlashProve (pinned at commit `9e2bdd8ff5bf9c62f18263d7dac189b0400b260c`, v0.16.0). Its design separates cryptographic binding and state-machine safety from detector accuracy.

To turn Sekisho's design into an Ethereum-wide standard, we separate primitives that apply to every model architecture and proof system from choices specific to Sekisho's bridge gate and FlashProve's token-buffer format.

### 1.1 Separation matrix

| Axis | Sekisho implementation (`SPEC.md`) | Universal ERC primitive | Why the ERC generalizes this way |
| :--- | :--- | :--- | :--- |
| Claim structure | `keccak256(abi.encode(keccak256("sekisho.claim.v1"), modelId, configHash, requestHash, policy))` where `requestHash` packs prompt, verdict token, and domain separator into 1,024 `uint32` token IDs. | Canonical `InferenceClaim` struct with five `bytes32` fields: `modelCommitment`, `inputCommitment`, `outputCommitment`, `policyCommitment`, and `context`, hashed with a versioned EIP-712 struct typehash. | Non-autoregressive classifiers (MLPs, CNNs, decision trees, Halo2 tensor circuits) take feature tensors as input and emit logits or class labels as output without a shared token sequence. Splitting `inputCommitment` from `outputCommitment` supports both tensor models and token-sequence LLMs. |
| Replay and domain context | `chainId`, `gate` address, and `withdrawalId` encoded as decimal digit tokens inside FlashProve's post-EOS filler region (`P+2 .. T-1`). | Explicit `bytes32 context` field in `InferenceClaim`: either `keccak256(abi.encode(block.chainid, consumer, actionId))` for single-use action-bound claims, or `bytes32(0)` for reusable content-addressed claims. | Placing replay protection in post-EOS filler tokens relies on causal attention and on the prover hashing unused filler positions (`SPEC.md` section 2.3 item 1). Hashing `context` directly into `claimDigest` onchain enforces domain separation for every model architecture. Setting `context = bytes32(0)` also supports deterministic, cacheable inferences (for example, scoring immutable contract bytecode). |
| Numerical and decoding policy | `configHash` (hash of `policy.txt`, `KL.bin`, `layout.txt` with lengths) plus `uint8 policy = 1` (FlashProve exact-match argmax; clipped-gap rejected). | Single `bytes32 policyCommitment` covering quantization format, rounding mode, fixed-point scale, lookup-table tolerance, or decoding rule (greedy argmax vs sampled distribution). | Different proof systems express numerical determinism differently: FlashProve pins `KL.bin` and exact-match argmax, EZKL pins Halo2 fixed-point `scale` and lookup bit-widths, and TEEs pin deterministic kernel flags. A `bytes32` commitment binds all of them uniformly. |
| Verifier interface | `IInferenceVerifier.verify(bytes32 claimDigest, bytes calldata proof) returns (bool)` plus `route() returns (bytes32)` returning `"mock"`, `"zkvm-groth16"`, or `"attested"`. | `IInferenceVerifier` (ERC-165) returning verification outcome alongside a machine-readable `AssuranceClass` enum (`Unverified`, `ValidityProof`, `WrappedValidityProof`, `Optimistic`, `TeeAttested`, `SignerAttested`), plus an optional async settlement interface. | Free-form `bytes32` route strings help UIs and logs, but consumer contracts need a typed enum or bitmask to enforce security policy in contract code (for example, accepting `ValidityProof` and `WrappedValidityProof` while rejecting `SignerAttested` and `Unverified`). |
| Mock safety | `MockVerifier` blocked outside Anvil (`chainId == 31337`) by `Deploy.s.sol`. | `AssuranceClass.Unverified = 0` rejected onchain by consumer route-bitmask checks (`require((allowedRoutesMask & (1 << uint8(assurance))) != 0)` with bit 0 unset). | Deployment scripts can be bypassed or misconfigured. Enforcing route classes in contract logic prevents test verifiers or attested signers from satisfying high-assurance gates on mainnet. |
| Submission authority | Permissionless `submitVerdict(id, v, proof)`: any caller can submit; proof validity is the sole authority; replay tracked by withdrawal `Status`, never by `keccak256(proof)`. | Proof-gated entrypoints do not restrict `msg.sender` for validity and key replay protection on `actionId` or `claimDigest`, never on proof bytes. | FlashProve proofs, ECDSA signatures without low-`s` checks, and unnormalized curve encodings can be mutated in non-binding bytes while still verifying (`SPEC.md` section 2.5). Keying on `claimDigest` or `actionId` blocks malleability replay and removes relayer censorship single points of failure. |
| Input snapshotting | `Features` struct computed inside `queue()` strictly from L1 bridge state (24-bucket hourly rolling outflows, token balance share, recipient history); `PromptCodec` maps features to fixed-width digit tokens. | Proof-gated contracts snapshot action inputs (or an immutable state root or commitment) at queue time before offchain proving begins. | Prevents time-of-check-to-time-of-use (TOCTOU) state drift and blocks operators or users from injecting unverified text into model inputs. Fixed-width encoding belongs in application codecs, not the core ERC. |
| Liveness and fallback | `GRACE = 1 hour` acceptance window; permissionless `escalate(id)` moves stalled withdrawals to `Locked(queuedAt + 7 days)`; `CLEAN` releases immediately; `SUSPICIOUS` locks for `now + 7 days`. | Bounded verification window (`deadline`) paired with a deterministic, permissionless fallback transition when no valid proof arrives before `deadline`. | Offchain GPU provers take seconds to hours, can crash, and can censor specific actions. Without a permissionless timeout path, a silent prover permanently freezes user funds. Whether a valid proof grants a fast path, blocks an action, or selects parameters remains application-specific. |
| Configuration governance | `SekishoConfig` enforces `CONFIG_DELAY = 7 days` via council `propose()` and `apply()`; council can `cancel()` or `releaseEarly()` locked withdrawals. | Changing `modelCommitment`, `policyCommitment`, or `verifier` respects a timelock and snapshots config epochs per queued action so mid-flight actions never evaluate against swapped parameters. | Governance roles (`onlyCouncil`, Safe multisigs) vary per protocol, so council overrides stay outside the core ERC. Config epoch snapshotting and update delays prevent governance front-running across every proof-gated application. |

### 1.2 Generalizable primitives extracted from Sekisho

#### Primitive 1: canonical claim digest with dual context modes

A consumer contract never trusts the prover to state what claim was proved. Instead, the consumer constructs the expected `InferenceClaim` from its own state and candidate output, hashes it into `claimDigest`, and asks the verifier whether `proof` establishes `claimDigest`.

Using an EIP-712 compatible struct hash over fixed 32-byte words avoids `abi.encodePacked` dynamic-offset collisions, costs minimal EVM gas, and allows `SignerAttested` and `TeeAttested` adapters to verify typed signatures without re-encoding:

```solidity
bytes32 constant INFERENCE_CLAIM_TYPEHASH = keccak256(
    "InferenceClaim(bytes32 modelCommitment,bytes32 inputCommitment,bytes32 outputCommitment,bytes32 policyCommitment,bytes32 context)"
);

struct InferenceClaim {
    bytes32 modelCommitment;
    bytes32 inputCommitment;
    bytes32 outputCommitment;
    bytes32 policyCommitment;
    bytes32 context;
}

function hashClaim(InferenceClaim memory c) internal pure returns (bytes32) {
    return keccak256(
        abi.encode(
            INFERENCE_CLAIM_TYPEHASH,
            c.modelCommitment,
            c.inputCommitment,
            c.outputCommitment,
            c.policyCommitment,
            c.context
        )
    );
}
```

Memory hashed is `6 * 32 = 192` bytes (`6` words). Under the EVM `KECCAK256` opcode schedule (`30 + 6 * words` gas, Yellow Paper Appendix G), computing `claimDigest` costs `30 + 6 * 6 = 66` gas plus negligible memory expansion.

Two standard `context` modes cover onchain consumers. For single-use action-bound claims, `context = keccak256(abi.encode(block.chainid, address(this), actionId))` hashes `3 * 32 = 96` bytes (`30 + 6 * 3 = 48` gas) and binds the proof to one chain, one consumer contract, and one action identifier. For reusable content-addressed claims, `context = bytes32(0)` lets multiple contracts read a deterministic inference verified once over an immutable input (such as verified contract creation bytecode or a finalized block's transaction root).

#### Primitive 2: prime scalar field boundary handling for `bytes32` digests

`claimDigest` is a 256-bit `keccak256` output in `[0, 2^256 - 1]`. Most algebraic proof systems operate over prime scalar fields strictly smaller than `2^256`:

- BN254 (`alt_bn128`) scalar field: `r = 21888242871839275222246405745257275088548364400416034343698204186575808495617` (`approx 2^253.60`, `< 2^254`). Roughly `81.10%` of uniform 256-bit hashes exceed `r` (`1 - r / 2^256 = 0.810969`).
- BLS12-381 scalar field: `r = 52435875175126190479447740508185965837690552500527637822603658699938581184513` (`approx 2^254.86`, `< 2^255`). Roughly `54.72%` of uniform 256-bit hashes exceed `r` (`1 - r / 2^256 = 0.547155`).
- Small STARK fields: Goldilocks (`p = 2^64 - 2^32 + 1`), BabyBear (`p = 15 * 2^27 + 1`), KoalaBear (`p = 127 * 2^24 + 1`), and Circle STARK Mersenne-31 (`p = 2^31 - 1`).

Rejecting `uint256(claimDigest) >= r` would cause `81.10%` of valid actions to fail permanently on BN254. Passing an unchecked `uint256` public input into a Solidity SNARK verifier that omits `require(pubInput < r)` introduces field-aliasing malleability, because `x` and `x + r` evaluate identically inside `ecMul`.

The ERC keeps `bytes32 claimDigest` at the Solidity interface boundary and leaves field encoding to `IInferenceVerifier` implementations through two safe patterns. Direct SNARK and STARK circuits use lossless limb decomposition: two 128-bit field elements on BN254 or BLS12-381 (`uint256(uint128(uint256(claimDigest) >> 128))` and `uint256(uint128(uint256(claimDigest)))`), five 63-bit limbs on Goldilocks, or nine 30-bit limbs on Mersenne-31. On BN254 Groth16, adding a second public input adds one `ecMul` (`6,000` gas) and one `ecAdd` (`150` gas) = `6,150` gas total. General-purpose zkVM wrappers use a masked public-values commitment: they commit `abi.encode(claimDigest)` inside the guest journal, and the Solidity gateway hashes `publicValues` with SHA-256 and masks the top 3 bits (`& ((1 << 253) - 1)`) to fit BN254 `r`, retaining `253` bits of preimage resistance and `126.5` bits of birthday collision resistance (as in Succinct's `SP1Verifier`).

#### Primitive 3: assurance class taxonomy

Sekisho strictly separates `R1` (`zkvm-groth16`) from `R2` (`attested`) and forbids presenting an attestation as a proof (`AGENTS.md`, `SPEC.md` section 2.6). Generalizing across Ethereum verifiable-compute routes yields six mutually exclusive values:

| Enum value | Name | Cryptographic or trust guarantee | Example backends |
| :--- | :--- | :--- | :--- |
| `0` | `Unverified` | None. Reserved for unset records and local development mocks. | Sekisho `MockVerifier` (Anvil only). |
| `1` | `ValidityProof` | Direct mathematical soundness of the inference circuit under the proof system's cryptographic assumptions (hash collision resistance, discrete log, or pairings plus SRS). | EZKL Halo2-KZG Plonk, Circom or Gnark Groth16, native Solidity STWO or STARK classifier (Spike S2 C3). |
| `2` | `WrappedValidityProof` | Mathematical soundness of an outer zkVM or recursion circuit verifying an inner inference verifier. Expands the trusted computing base (TCB) to include guest-binary equivalence, zkVM ISA constraints, and wrapper SRS. | Sekisho R1 (`ZkVmVerifier`: FlashProve C++, WASM, or Bend verifier inside SP1 or RISC Zero wrapped in BN254 Groth16). |
| `3` | `Optimistic` | Economic fraud-proof security: bonded asserter claims inference validity, and no challenger disproved the claim during a finalized dispute window (`>= challengePeriod`) with available data. | EigenLayer or Symbiotic optimistic ML AVS, interactive bisection over EIP-4844 blob commitments. |
| `4` | `TeeAttested` | Hardware enclave isolation and remote attestation root of trust: a pinned enclave measurement (`MRENCLAVE`, `MRTD`, or launch digest) executed the verifier or model and signed `claimDigest`. Vulnerable to side channels or vendor root compromise. | Intel SGX or TDX (`dcap`), AMD `sev-snp`, NVIDIA H100 Confidential Computing verified via EIP-7951 (`P256VERIFY`) or onchain quote registry. |
| `5` | `SignerAttested` | Institutional or committee honesty: a registered EOA, multisig, or threshold operator committee signed `claimDigest` without cryptographic proof or hardware enclave quote. | Sekisho R2 (`AttestedVerifier` EIP-712 signature). |

Separating `ValidityProof` (`1`) from `WrappedValidityProof` (`2`) reflects a concrete TCB difference documented in `ARCHITECTURE.md` section 3. Wrapping an offchain C++ verifier inside a RISC-V zkVM introduces two failure surfaces absent from a direct circuit: compiler or cross-target semantic divergence between the reference verifier (for example, FlashProve's Lean specification vs C++ `cp_verify` compiled to `riscv32im`) and soundness bugs or trusted-setup compromise in the outer zkVM recursion pipeline. High-value consumers may accept both (`mask = (1 << 1) | (1 << 2) = 0x06`) or restrict to `ValidityProof` (`0x02`) once native recursion matures.

#### Primitive 4: proof-gated action safety invariants

Sekisho's state machine (`SPEC.md` section 2.2, invariants S1 through S5) yields five universal invariants for any proof-gated smart contract:

1. Snapshot determinism: `inputCommitment` is fixed in contract storage when the action is queued (`t = queuedAt`). Subsequent blocks, mempool transactions, or offchain relayer parameters cannot alter `inputCommitment`.
2. Bounded proof window (`deadline`): proof submissions are accepted only while `status == Pending` and `block.timestamp <= queuedAt + gracePeriod`.
3. Single settlement (idempotence): at most one proof transition executes per `actionId` (Sekisho S3). Once transitioned out of `Pending`, replay of the same or an alternate valid proof reverts.
4. Guaranteed liveness fallback: once `block.timestamp > queuedAt + gracePeriod`, any address (`msg.sender` unrestricted) can trigger `escalate(actionId)` to move the action into a safe default state without a proof. If the fallback enters a review lock (`unlockAt`), the contract enforces `unlockAt >= block.timestamp + minReviewPeriod` (or configures `lockPeriod > gracePeriod + minReviewPeriod`) so prover silence cannot shorten the human review window.
5. Configuration epoch isolation (strengthening Sekisho S5): in Sekisho, `CONFIG_DELAY = 7 days` and `GRACE = 1 hour`. However, if governance proposes a config update at `t = 0` and an action is queued at `t = 7 days - 5 minutes`, applying the config at `t = 7 days` swaps `modelCommitment` mid-flight if the gate reads live config storage during `submitVerdict`. Proof-gated contracts should store `uint32 configEpoch` (packing into the same 256-bit storage slot as `uint64 queuedAt` and `uint8 status`) when queuing an action, verifying against the exact config epoch active at `queuedAt`, while still enforcing `CONFIG_DELAY` before a newly proposed epoch activates for new actions.

---

## 2. Attack taxonomy and negative controls (generalizing `SPEC.md` sections 7 and 9)

Naive verifiable-inference integrations check `verifyProof(proof, publicInputs)` and assume the surrounding contract is secure. Below is every failure mode captured by Sekisho's negative controls plus EVM-specific vector extensions.

| # | Attack vector | Naive contract defect | Concrete exploit scenario | Standard mitigation |
| :--- | :--- | :--- | :--- | :--- |
| V1 | Model substitution | Verifies a valid ZK proof without binding `modelCommitment` to consumer config. | Attacker proves `CLEAN` using a fine-tuned or constant-output model with valid Groth16 math. | Include `modelCommitment` inside `claimDigest` from consumer-pinned config. |
| V2 | Hyperparameter or config substitution | Commits weights (`modelId`) but omits tokenizer, layout, quantization scale, or `KL.bin` tables. | Attacker alters fixed-point scaling or FlashProve `KL.bin` and `layout.txt` so weights evaluate to a flipped class. | Commit `policyCommitment` (covering config tables and lengths) inside `claimDigest`. |
| V3 | Decoding or tolerance downgrade | Accepts relaxed numerical tolerance or stochastic sampling proof for a deterministic gate. | Prover switches from greedy argmax (`exact match`) to top-k or clipped-gap policy so a `0.02` probability token passes verification. | Pin `policyCommitment` to exact deterministic policy; verifier rejects proofs produced under weaker modes. |
| V4 | Offchain input injection or TOCTOU drift | Pipeline computes features offchain from RPC calls or user-supplied strings. | Attacker drains bridge across two transactions in one block; offchain watcher proves against pre-drain balance, or operator injects prompt-override tokens. | Compute or commit inputs onchain inside `queue()` from contract state or state roots only. |
| V5 | Tokenizer or serialization non-canonicity | Hashes raw text strings onchain while prover proves over BPE token IDs offchain. | String `"10000"` tokenizes as `[10000]` or `[100, 00]`; prover picks a non-standard split that alters transformer attention and flips the verdict while decoding to identical text. | Build canonical token IDs or fixed-width tensor bytes deterministically (`PromptCodec` fixed-width digit tokens) and commit that exact byte representation. |
| V6 | Output or verdict substitution | `output` passed as an unverified function parameter beside `proof` rather than bound in `claimDigest`. | Prover generates a valid proof where model output was `SUSPICIOUS`, then calls `submitVerdict(id, CLEAN, proof)`. | Reconstruct `outputCommitment` from the submitted `output` parameter onchain before computing `claimDigest`. |
| V7 | Same-contract cross-action replay | `claimDigest` binds `(model, promptTemplate, CLEAN)` without unique `actionId` or per-action inputs. | Attacker reuses a valid `CLEAN` proof from a `$10` withdrawal (or identical feature bucket) to release a `$10M` withdrawal. | Bind unique `actionId` inside `context` even when two actions share identical feature values. |
| V8 | Cross-contract and cross-chain replay | `context` includes `actionId` (`1`) but omits `block.chainid` and consumer `address(this)`. | Attacker takes valid proof for `actionId = 1` from Sepolia testnet (or an L2 deployment with the same model) and replays it on Ethereum mainnet `actionId = 1`. | Define action-bound context as `keccak256(abi.encode(block.chainid, address(this), actionId))`. |
| V9 | Proof-byte malleability replay | Replay mapping checks `require(!usedProofs[keccak256(proof)])` instead of tracking `claimDigest` or `actionId` state. | Attacker flips unconstrained padding bytes in a FlashProve proof or mutates non-canonical ECDSA or wrapper bytes to obtain a distinct `keccak256(proof)` for the same claim. | Never use `keccak256(proof)` as an identifier (`SPEC.md` section 2.5); enforce one-transition state per `actionId` or `settled[claimDigest]`. |
| V10 | Assurance-route downgrade or spoofing | Consumer checks `verifier.verify(...) == true` without inspecting `AssuranceClass`, or deploys `MockVerifier` by mistake. | Compromised hot key in a `SignerAttested` fallback adapter signs fraudulent `CLEAN` verdicts for a vault intended to require validity proofs. | Verifier returns `AssuranceClass`; consumer checks `(allowedRoutesMask & (1 << uint8(assurance))) != 0` with `Unverified` (`0`) cleared. |
| V11 | Scalar field aliasing (`input >= r`) | Custom SNARK adapter reduces `uint256(claimDigest) % r` or skips `require(pubInput < r)`. | Two 256-bit inputs congruent modulo BN254 `r` satisfy the same pairing check (`ecMul` reduces scalars mod `r`). | Enforce strict canonical limb encoding (`two uint128` limbs `< 2^128 < r`) and `require(limb < r)` inside verifier contracts. |
| V12 | Governance front-running (mid-flight swap) | Owner can update `modelCommitment` or `verifier` with zero delay or live-reads mutable config on pending actions. | Compromised admin swaps `verifier` to a malicious contract in the block before `submitVerdict`, draining pending actions before users can react. | Enforce `CONFIG_DELAY` timelock on updates and snapshot `configEpoch` per queued action. |
| V13 | Prover censorship or liveness deadlock | Contract releases or refunds funds only upon receiving a valid proof, with no timeout transition. | Prover crashes, runs out of GPU memory, or demands ransom from a user to prove their withdrawal; funds lock forever. | Require a bounded `gracePeriod` followed by a permissionless `escalate` timeout fallback. |
| V14 | Late-verdict race after escalation | `submitVerdict` checks `verdict == None` but forgets to check `status == Pending` and `block.timestamp <= deadline`. | Action is escalated and cancelled by security council at day 2; attacker later submits a slow `CLEAN` proof at day 3 to force payout. | Accept verdicts only when `status == Pending && block.timestamp <= deadline`. |

---

## 3. Quantitative analysis of proof size, gas, and EVM constraints

All calculations below reflect Ethereum mainnet consensus and execution rules active as of December 2026, incorporating Istanbul (EIP-1108, EIP-2028), Dencun (EIP-4844, activated 13 March 2024), Pectra (EIP-2537, EIP-7623, EIP-7691, activated 7 May 2025), and Fusaka (EIP-7594, EIP-7825, EIP-7934, EIP-7935, EIP-7951, activated 3 December 2025).

### 3.1 Calldata gas mechanics: EIP-2028 and EIP-7623 floor

Under EIP-2028 (Istanbul), standard execution calldata costs `4` gas per zero byte (`0x00`) and `16` gas per non-zero byte (`0x01` through `0xff`).

EIP-7623 (Pectra) introduced a transaction-level calldata floor to price data-heavy transactions that do not pay commensurate EVM execution gas. Define calldata tokens as:

```
tokens_in_calldata = zero_bytes + 4 * nonzero_bytes
```

With protocol constants `STANDARD_TOKEN_COST = 4` and `TOTAL_COST_FLOOR_PER_TOKEN = 10`, total gas for a standard contract-call transaction (`isContractCreation == 0`, after net gas refunds) is:

```
tx.gasUsed = 21,000 + max(
    4 * tokens_in_calldata + execution_gas_used,
    10 * tokens_in_calldata
)
```

*(Note: For contract creation transactions, EIP-7623 adds `32,000 + 2 * ceil(len(calldata) / 32)` per EIP-3860 inside the left branch of `max(...)`. Proof submissions call deployed contracts, so `isContractCreation == 0`.)*

Comparing the two branches inside `max(...)` gives the exact EIP-7623 floor crossover threshold:

```
10 * tokens_in_calldata > 4 * tokens_in_calldata + execution_gas_used
<=> execution_gas_used < 6 * tokens_in_calldata
<=> execution_gas_used < 24 * nonzero_bytes + 6 * zero_bytes
```

- When `execution_gas_used >= 6 * tokens_in_calldata` (high compute per byte, such as Groth16 or Plonk pairing checks), the standard EIP-2028 rate (`16` gas per non-zero byte, `4` gas per zero byte) applies on top of `execution_gas_used`.
- When `execution_gas_used < 6 * tokens_in_calldata` (large proofs posted with low or moderate EVM execution, or pure DA submissions), the EIP-7623 floor binds at `40` gas per non-zero byte and `10` gas per zero byte, absorbing `execution_gas_used` up to `6 * tokens_in_calldata`.
- EIP-7623 also requires `tx.gasLimit >= 21,000 + 10 * tokens_in_calldata` during transaction validation before execution starts.

### 3.2 Exact calldata gas calculations by proof size

Because Ethereum protocol constants (`txSlotSize = 32 KiB`, `txMaxSize = 128 KiB`, EIP-4844 blob `= 128 KiB`, EIP-7934 `MAX_BLOCK_SIZE = 10 MiB`) use binary powers of two (`1 KiB = 1,024` bytes, `1 MiB = 1,048,576` bytes), Table 3.2A computes exact gas for binary sizes (`1 KiB`, `32 KiB`, `128 KiB`, `1 MiB`, `10 MiB`), alongside `256 B` (uncompressed BN254 Groth16) and `18,780,000 B` (`18.78 MB` decimal, FlashProve Llama 4 Maverick average from `SPEC.md` section 2.7). Table 3.2B gives the exact decimal SI equivalents (`1,000 B` to `10,000,000 B`).

*(Conditions: pure proof payload bytes before 4-byte selector and 64-byte ABI `bytes` offset and length words, `isContractCreation = 0`. "Uniform random" sets `nonzero_bytes = floor(N * 255 / 256)` and `zero_bytes = N - nonzero_bytes`, matching Fiat-Shamir hashed proof transcripts.)*

#### Table 3.2A: binary proof sizes (KiB and MiB) and FlashProve benchmark

| Proof payload size | Exact bytes (`N`) | Byte distribution | `tokens_in_calldata` | EIP-2028 calldata gas (`4 * tokens`) | EIP-7623 floor gas (`10 * tokens`) | Min tx gas (`21,000 + floor`, `exec = 0`) | `exec_gas` crossover (`6 * tokens`) |
| :--- | ---: | :--- | ---: | ---: | ---: | ---: | ---: |
| 256 B (Groth16) | `256` | 100% non-zero | `1,024` | `4,096` | `10,240` | `31,240` | `6,144` |
| 1 KiB | `1,024` | 100% non-zero | `4,096` | `16,384` | `40,960` | `61,960` | `24,576` |
| 1 KiB | `1,024` | Uniform (`255/256` NZ) | `4,084` | `16,336` | `40,840` | `61,840` | `24,504` |
| 1 KiB | `1,024` | 100% zero (lower bound) | `1,024` | `4,096` | `10,240` | `31,240` | `6,144` |
| 32 KiB | `32,768` | 100% non-zero | `131,072` | `524,288` | `1,310,720` | `1,331,720` | `786,432` |
| 32 KiB | `32,768` | Uniform (`255/256` NZ) | `130,688` | `522,752` | `1,306,880` | `1,327,880` | `784,128` |
| 32 KiB | `32,768` | 100% zero (lower bound) | `32,768` | `131,072` | `327,680` | `348,680` | `196,608` |
| 128 KiB | `131,072` | 100% non-zero | `524,288` | `2,097,152` | `5,242,880` | `5,263,880` | `3,145,728` |
| 128 KiB | `131,072` | Uniform (`255/256` NZ) | `522,752` | `2,091,008` | `5,227,520` | `5,248,520` | `3,136,512` |
| 128 KiB | `131,072` | 100% zero (lower bound) | `131,072` | `524,288` | `1,310,720` | `1,331,720` | `786,432` |
| 1 MiB | `1,048,576` | 100% non-zero | `4,194,304` | `16,777,216` | `41,943,040` | `41,964,040` | `25,165,824` |
| 1 MiB | `1,048,576` | Uniform (`255/256` NZ) | `4,182,016` | `16,728,064` | `41,820,160` | `41,841,160` | `25,092,096` |
| 1 MiB | `1,048,576` | 100% zero (lower bound) | `1,048,576` | `4,194,304` | `10,485,760` | `10,506,760` | `6,291,456` |
| 10 MiB | `10,485,760` | 100% non-zero | `41,943,040` | `167,772,160` | `419,430,400` | `419,451,400` | `251,658,240` |
| 10 MiB | `10,485,760` | Uniform (`255/256` NZ) | `41,820,160` | `167,280,640` | `418,201,600` | `418,222,600` | `250,920,960` |
| 10 MiB | `10,485,760` | 100% zero (lower bound) | `10,485,760` | `41,943,040` | `104,857,600` | `104,878,600` | `62,914,560` |
| 18.78 MB (FlashProve) | `18,780,000` | 100% non-zero | `75,120,000` | `300,480,000` | `751,200,000` | `751,221,000` | `450,720,000` |
| 18.78 MB (FlashProve) | `18,780,000` | Uniform (`255/256` NZ) | `74,899,920` | `299,599,680` | `748,999,200` | `749,020,200` | `449,399,520` |
| 18.78 MB (FlashProve) | `18,780,000` | 100% zero (lower bound) | `18,780,000` | `75,120,000` | `187,800,000` | `187,821,000` | `112,680,000` |

#### Table 3.2B: decimal proof sizes (1,000-byte multiples)

| Decimal label | Exact bytes (`N`) | 100% non-zero EIP-2028 (`16 * N`) | 100% non-zero EIP-7623 floor (`40 * N`) | Min tx gas (100% NZ, `21k + 40 * N`) | 100% zero EIP-7623 floor (`10 * N`) |
| :--- | ---: | ---: | ---: | ---: | ---: |
| 1 KB | `1,000` | `16,000` | `40,000` | `61,000` | `10,000` |
| 32 KB | `32,000` | `512,000` | `1,280,000` | `1,301,000` | `320,000` |
| 128 KB | `128,000` | `2,048,000` | `5,120,000` | `5,141,000` | `1,280,000` |
| 1 MB | `1,000,000` | `16,000,000` | `40,000,000` | `40,021,000` | `10,000,000` |
| 10 MB | `10,000,000` | `160,000,000` | `400,000,000` | `400,021,000` | `100,000,000` |

### 3.3 Transaction caps, mempool propagation, and block limits

Four Ethereum limits constrain proof payloads before EVM verification opcodes run.

First, EIP-7825 (Fusaka, activated 3 December 2025) caps any single transaction's `gasLimit` at `2^24 = 16,777,216` gas (`MAX_TX_GAS`). Transactions exceeding `16,777,216` gas are invalid at both txpool admission and consensus block validation. Combining EIP-7825 (`16,777,216` gas) with EIP-7623 (`21,000` intrinsic gas plus `40` gas per non-zero byte or `10` gas per zero byte) sets the strict protocol calldata ceiling per transaction:

- Maximum non-zero calldata bytes in one transaction: `floor((16,777,216 - 21,000) / 40) = floor(16,756,216 / 40) = 418,905` bytes (`409.09 KiB`).
- Maximum uniform-random bytes (`255/256` non-zero, `39.8828125` gas per byte average): `floor(16,756,216 / 39.8828125) = 420,136` bytes (`410.29 KiB`).
- Maximum all-zero calldata bytes: `floor((16,777,216 - 21,000) / 10) = 1,675,621` bytes (`1.60 MiB`).

Any single-transaction calldata proof of `1 MiB` (`1,048,576` non-zero bytes = `41,964,040` gas, `2.50x` cap), `10 MiB` (`419,451,400` gas, `25.00x` cap), or `18.78 MB` (`749,020,200` gas uniform, `44.64x` cap) is invalid at the consensus layer.

Second, standard P2P mempool admission in `go-ethereum` (`core/txpool/legacypool`) enforces `txMaxSize = 128 KiB`:

```
txSlotSize = 32 * 1024 = 32,768 bytes (32 KiB)
txMaxSize  = 4 * txSlotSize = 131,072 bytes (128 KiB)
```

Any non-blob transaction whose RLP wire encoding exceeds `131,072` bytes fails `validateTx` with `ErrOversizedData` and does not propagate over public `devp2p` transaction gossip. Accounting for the RLP transaction envelope, ECDSA signature, 4-byte function selector, ABI `bytes` offset and length words, and `claimDigest` arguments (`~180` to `250` bytes), practical calldata proof size on the public mempool caps near `130.8 KiB` (`~130,820` bytes). Payloads between `128 KiB` and `409 KiB` are consensus-valid under EIP-7825 and EIP-7623 only if submitted directly to block builders over private RPCs.

Third, validators raised Ethereum mainnet's block gas limit from `30,000,000` gas (2021 through 2024) to `36,000,000` and `45,000,000` gas in 2025, reaching `60,000,000` gas on 25 November 2025 ahead of Fusaka (standardized as client default in EIP-7935). Because EIP-7825 decouples single-transaction gas (`16,777,216` max) from block gas (`60,000,000`), raising the block gas limit to `60M` or `100M+` increases how many proofs fit per block, not the maximum size or gas of a single synchronous proof verification transaction.

Fourth, EIP-7934 (Fusaka) caps RLP-encoded execution block size at `MAX_RLP_BLOCK_SIZE = 8,388,608` bytes (`8 MiB`), derived from the `10 MiB` (`10,485,760` B) consensus gossip maximum minus a `2 MiB` (`2,097,152` B) consensus-block framing safety margin. Even splitting a `10 MiB` or `18.78 MB` proof across multiple calldata chunks within one block violates EIP-7934.

### 3.4 EIP-4844 and EIP-7594 blobs: capacity, precompile cost, pruning, and EVM blindness

Type-3 blob-carrying transactions (EIP-4844 in Dencun, scaled by EIP-7691 in Pectra and EIP-7594 PeerDAS in Fusaka) provide ephemeral data availability with separate multidimensional fee pricing (`blob_base_fee`, `GAS_PER_BLOB = 2^17 = 131,072` blob gas).

#### Exact blob parameters

- Gross blob size is `FIELD_ELEMENTS_PER_BLOB * BYTES_PER_FIELD_ELEMENT = 4,096 * 32 = 131,072` bytes (`128 KiB`).
- Usable arbitrary payload per blob is constrained because each 32-byte element must sit strictly below the BLS12-381 scalar modulus `BLS_MODULUS = 0x73eda753299d7d483339d80809a1d80553bda402fffe5bfeffffffff00000001` (`~254.86` bits). Simple 31-byte chunking yields `4,096 * 31 = 126,976` bytes (`124 KiB`) per blob; tight 254-bit packing yields `floor(4,096 * 254 / 8) = 130,048` bytes (`127 KiB`) per blob.
- Per-transaction blob count is capped at `MAX_BLOBS_PER_TX = 6` in EIP-7594 (Fusaka), even as block-level blob targets scale higher through EIP-7691 (`6` target, `9` max) and EIP-7892 Blob-Parameter-Only forks. One transaction can attach at most `6 * 131,072 = 786,432` bytes gross (`761,856` bytes with 31-byte packing, `780,288` bytes with 254-bit packing). An `18.78 MB` (`18,780,000` B) native FlashProve proof requires `ceil(18,780,000 / 126,976) = 148` blobs (`145` blobs bit-packed) spread across at least `ceil(148 / 6) = 25` separate transactions.
- Consensus-layer retention is governed by `MIN_EPOCHS_FOR_BLOB_SIDECARS_REQUESTS = 4,096` epochs. At `32` slots per epoch and `12` seconds per slot, `4,096 * 32 * 12 = 1,572,864` seconds (`436.91` hours or `18.2044` days). After `4,096` epochs, consensus peers may prune raw blob sidecars, leaving only the 32-byte `versioned_hash` onchain.

#### Why direct EVM execution cannot loop over raw blob bytes

The EVM has no opcode to read raw blob payload bytes. The `BLOBHASH` opcode (`0x49`, `3` gas) returns only the 32-byte versioned hash (`0x01 || sha256(kzg_commitment)[1:32]`) of the `i`-th blob attached to the current transaction.

To inspect even one 32-byte field element inside the EVM, a contract must call the KZG point evaluation precompile at address `0x0a` (`POINT_EVALUATION_PRECOMPILE_GAS = 50,000` gas), passing `192` bytes (`versioned_hash || z || y || commitment || kzg_proof`) to verify `P(z) == y`. Opening all `4,096` field elements of a single `128 KiB` blob inside Solidity would cost:

```
4,096 * 50,000 gas = 204,800,000 gas
```

That equals `12.21` times EIP-7825's `16,777,216` single-transaction gas cap just to read `128 KiB` of data, before running any verification logic.

#### How blobs help verifiable inference

Blobs do not support direct Solidity loops over multi-hundred-kilobyte proofs. They enable two asynchronous or hybrid settlement designs.

In optimistic or interactive fraud proofs (`AssuranceClass.Optimistic`), a prover posts intermediate layer commitments or execution trace chunks in `1` to `6` blobs (`BLOBHASH` stored in contract state) alongside `claimDigest` and a slashable bond. Offchain challengers download the blob sidecars at zero EVM gas. If a layer transition is invalid, the challenger runs an interactive bisection game (or one-step fault proof) and calls precompile `0x0a` (`50,000` gas per point) on only the `1` to `3` disputed field elements (`50k` to `150k` gas total). The total challenge and bisection deadline must finish strictly within the `18.20`-day (`4,096`-epoch) blob retention window (for example, `7 days`, matching Sekisho's `LOCK`) so unpruned blob sidecars remain retrievable on the P2P network.

In batched SNARK proof-of-equivalence (`AssuranceClass.ValidityProof` or `WrappedValidityProof`), an aggregator packs hundreds of `InferenceClaim` transcripts into a blob to save calldata gas. An outer SNARK computes a Fiat-Shamir evaluation point `z = H(versioned_hash, internal_transcript_hash)` and evaluates the blob polynomial `y = P(z)` inside the circuit. Onchain, the verifier calls `0x0a` once (`50,000` gas) plus one Groth16 or Plonk check (`~220k` to `270k` gas) to bind all `4,096` blob elements to the SNARK proof in `~300,000` total gas.

### 3.5 Verification execution gas across proof systems and precompiles

#### Underlying EVM cryptographic precompiles

- BN254 (`alt_bn128`), EIP-196 and EIP-197 repriced by EIP-1108 (Istanbul): `ecAdd` (`0x06`) costs `150` gas; `ecMul` (`0x07`) costs `6,000` gas; `ecPairing` (`0x08`) costs `34,000 * k + 45,000` gas for `k` `(G1, G2)` point pairs (`192 * k` input bytes).
- BLS12-381, EIP-2537 (Pectra, activated 7 May 2025): `BLS12_G1ADD` (`0x0b`) costs `375` gas; `BLS12_G1MUL` (`0x0c`) costs `12,000` gas; `BLS12_G1MSM` (`0x0d`) provides discounted multi-scalar multiplication; `BLS12_PAIRING_CHECK` (`0x0f`) costs `32,600 * k + 37,700` gas for `k` pairs (`384 * k` input bytes; `k = 4` costs `168,100` gas vs `181,000` gas on BN254, with `384` B uncompressed Groth16 proofs vs `256` B on BN254).
- secp256k1 (`ECRECOVER`, `0x01`): `3,000` gas (`128` input bytes).
- NIST P-256 / secp256r1 (`P256VERIFY`, `0x100`), EIP-7951 (Fusaka, activated 3 December 2025): `6,900` gas (`160` input bytes), replacing `~3,000,000`-gas Solidity P-256 arithmetic for hardware TEE and HSM signatures.
- BLAKE2b F-compression (`BLAKE2F`, `0x09`), EIP-152: `1` gas per round (`12` rounds = `12` gas per `128`-byte block), relevant because FlashProve's Merkle and transcript hashing uses BLAKE2b (`S1-onchain-verifier-route.md`).

#### Comparative proof-system table on Ethereum L1

| Proof or attestation system | Typical proof size | Calldata gas (EIP-2028 / EIP-7623 floor) | Verification execution gas | Total L1 tx gas (incl. `21k` base) | EIP-7623 floor binds? | L1 synchronous status and route class |
| :--- | :--- | :--- | :--- | :--- | :--- | :--- |
| BN254 Groth16 (direct circuit, Circom or Gnark) | `256 B` uncompressed (`128 B` compressed offchain) | `4,096` / `10,240` | `~195,000 - 215,000` (`k=4` pairing = `181,000` + `m * 6,150` public limbs + curve checks) | `~220,000 - 245,000` | No (`exec >> 6,144`) | Viable (`ValidityProof`). Lowest L1 gas; requires circuit-specific trusted setup. |
| zkVM Groth16 wrapper (SP1 or RISC Zero over BN254) | `260 B` (`4 B` version selector + `256 B` seal) | `4,160` / `10,400` | `~245,000 - 325,000` (`SP1Verifier` ~`270k` total; `RiscZeroGroth16Verifier` ~`300k-350k` total incl. router and journal hash) | `~270,000 - 350,000` | No (`exec >> 6,240`) | Viable (`WrappedValidityProof`). Sekisho R1 target (`< 500k` gas budget in `PRD.md` Q1). Constant gas regardless of guest cycles. |
| BN254 FFLONK (SnarkJS or Polygon) | `768 B` (`24 * 32 B` words; ~`400-500 B` compressed) | `12,288` / `30,720` | `~205,000 - 235,000` (`k=2` pairings = `113,000` + 5 EC scalar muls + field ops) | `~240,000 - 270,000` | No (`exec >> 18,432`) | Viable (`ValidityProof` or `WrappedValidityProof`). Universal Powers-of-Tau SRS; ~90% higher verifier deployment gas than Groth16. |
| BN254 Plonk or Halo2-KZG (SP1 Plonk, EZKL Halo2) | `800 B - 2,048 B` (`SP1 Plonk` = `868 B`; `EZKL` ~`0.8 - 2 KiB`) | `12,800 - 32,768` / `32,000 - 81,920` | `~290,000 - 950,000+` (`k=2` pairings + MSM, vanishing, and lookup evaluations in EVM) | `~325,000 - 1,000,000+` | No (`exec >> 19k-49k`) | Viable (`ValidityProof` or `WrappedValidityProof`). Large EZKL circuits with many lookup columns often wrap recursively to stay near `~250k-350k` gas. |
| Transparent STARKs on EVM (Stone, Winterfell, STWO / Circle STARK) | `40 KiB - 200 KiB` (scales $O(\log^2 T)$ with trace and FRI queries) | `655k - 3.28M` (2028) / `1.64M - 8.19M` (7623 floor) | `~1,200,000 - 5,000,000+` (thousands of Merkle path hashes and FRI folding steps in Solidity) | `~2,000,000 - 8,200,000+` | Sometimes (binds if `exec < 24 * N`, e.g., `< 2.46M` gas at `100 KiB`) | Borderline or batch-only. Fits single public tx only below `~128 KiB` (`txMaxSize`). Economical via SHARP-style batching (`Async`) or small classifiers (Spike S2 C3 if `< 50 KiB`). |
| Native ML proofs (GKR, sumcheck, FlashProve, DeepProve) | `500 KiB - 27 MiB` (FlashProve Maverick `18.78 MB`, TinyLlama `17.6 MB`; DeepProve GPT-2 `10.7 MiB`, Gemma 3 `27 MiB`) | `187.8M - 1,132M+` (7623 floor) | Hundreds of millions to billions of EVM gas (21 s C++ and 3.53 GB RAM for FlashProve Maverick) | Impossible directly (`11x - 67x` EIP-7825 `16.78M` tx cap) | Exceeds EIP-7825 and `txMaxSize` (`128 KiB`) | Ruled out for direct L1 calldata (Sekisho R0). Requires zkVM or SNARK compression (`WrappedValidityProof`) or async settlement (`Optimistic` or batch aggregator). |
| TEE enclave attestation (`TeeAttested`) | `65 B - 160 B` per-claim sig (plus ~`4 - 8 KiB` one-time quote registration) | `1,040 - 2,560` / `2,600 - 6,400` | `~10,000 - 30,000` per claim (`ecrecover` `3,000` gas or EIP-7951 `P256VERIFY` `6,900` gas + enclave status `SLOAD`) | `~32,000 - 55,000` (one-time quote registration: `~300k - 1.5M` gas) | No | Viable (`TeeAttested`). Sub-second latency; hardware and vendor trust boundary disclosed onchain. |
| Signer or committee attestation (`SignerAttested`, Sekisho R2) | `65 B` (EIP-712 `ecdsa`) or `192 B` (aggregated BLS12-381 sig) | `1,040 - 3,072` / `2,600 - 7,680` | `~8,000 - 110,000` (`ecrecover` `3,000` gas or EIP-2537 `k=2` BLS pairing `102,900` gas) | `~30,000 - 135,000` (Sekisho R2 `ecdsa`: `~30k - 45k`) | No | Viable (`SignerAttested`). Lowest latency and compute cost; strictly an institutional or committee trust route. |

*(Sources: EIP-1108, EIP-2028, EIP-2537, EIP-4844, EIP-7594, EIP-7623, EIP-7825, EIP-7934, and EIP-7951 specifications on `eips.ethereum.org`; Succinct `SP1Verifier` docs; RISC Zero `RiscZeroGroth16Verifier` docs; FlashProve `guide/performance.md` at commit `9e2bdd8`; Hallmark PR #190; Lagrange DeepProve benchmarks.)*

---

## 4. Proving-system-agnostic ERC architecture for all viable routes

The gap between `256 B` Groth16 proofs (`~230k` gas) and `18.78 MB` native ML proofs (`749M` gas floor) shows why single-pattern interfaces fall short. An interface that assumes every proof fits synchronously in `bytes calldata proof` excludes native GKR and STARK batch aggregators as well as optimistic dispute games. Conversely, an interface built solely around multi-transaction oracle callbacks adds unnecessary storage, latency, and relayer fees to succinct proofs.

A two-layer ERC design accommodates all five assurance routes while keeping consumer contracts (`SekishoGate` and equivalents) identical.

### 4.1 Layer 1: synchronous core verifier (`IInferenceVerifier`, ERC-165)

```solidity
enum AssuranceClass {
    Unverified,           // 0: invalid / local mock only
    ValidityProof,        // 1: direct succinct cryptographic proof
    WrappedValidityProof, // 2: recursive or zkVM-wrapped proof of an inner verifier
    Optimistic,           // 3: finalized challenge-period assertion
    TeeAttested,          // 4: hardware enclave measurement + signature
    SignerAttested        // 5: authorized signer or threshold committee signature
}

interface IInferenceVerifier /* is IERC165 */ {
    /// @notice Verifies `evidence` for `claimDigest` and returns the assurance class established.
    /// @dev Must return `(false, AssuranceClass.Unverified)` or revert if verification fails.
    ///      Must not return `valid == true` with `AssuranceClass.Unverified` on non-test networks.
    function verifyInference(
        bytes32 claimDigest,
        bytes calldata evidence
    ) external view returns (bool valid, AssuranceClass assurance);

    /// @notice Returns the bitmask of `AssuranceClass` values this verifier can produce.
    function supportedAssuranceClasses() external view returns (uint8 mask);
}
```

Making `verifyInference` a `view` function returning `(bool valid, AssuranceClass assurance)` solves three problems at once. First, calling `verifier.verifyInference(...)` via EVM `STATICCALL` guarantees at the protocol level that an untrusted or newly swapped verifier adapter cannot mutate state or reenter the consumer. Second, returning `AssuranceClass` atomically from `verifyInference` (rather than a separate static `route()` getter) lets hybrid gateway verifiers (such as a router supporting both `WrappedValidityProof` Groth16 seals and `TeeAttested` fast-path enclaves, or reading finalized `Optimistic` records) report the exact assurance established by that specific `evidence` payload. Third, a consumer enforces its route policy in one bitmask check:

```solidity
(bool valid, AssuranceClass assurance) = verifier.verifyInference(claimDigest, evidence);
if (!valid || (allowedAssuranceMask & (uint8(1) << uint8(assurance))) == 0) {
    revert InvalidInferenceProof(claimDigest, assurance);
}
```

### 4.2 Layer 2: staged and asynchronous settlement extension (`IAsyncInferenceVerifier`)

A `view` function in Layer 1 also supports optimistic fraud-proof systems, EIP-4844 blob-backed verifiers, and SHARP-style multi-claim STARK batch aggregators without changing a single line of the consumer contract, using two-step settlement with `STATICCALL` receipt verification.

In step A (asynchronous staging and settlement on the verifier), offchain provers or aggregators interact directly with `IAsyncInferenceVerifier` across one or more transactions (posting EIP-4844 blobs, waiting out a 7-day optimistic challenge period, or settling a `4M`-gas STARK proof covering a Merkle tree of `1,024` inference claims). Once finalized, the async verifier writes either a per-claim settlement slot (`mapping(bytes32 => SettlementRecord)`) or a batch Merkle root (`mapping(bytes32 batchId => BatchSettlement)`, costing one `20,000`-gas `SSTORE` amortized across `N` claims = `~20` gas per claim at `N = 1,024`), and emits `InferenceClaimSettled(bytes32 indexed claimDigest, AssuranceClass indexed assurance, bytes32 indexed settlementRef)`.

In step B (uniform consumption via Layer 1 `verifyInference`), any caller triggers the consumer action (`gate.submitVerdict(actionId, output, evidence)`). For per-claim storage settlement, `evidence` is empty (`""`): `verifyInference(claimDigest, "")` performs one `SLOAD` (`2,100` gas cold or `100` gas warm), checks `block.timestamp >= record.finalizedAt && !record.disputed`, and returns `(true, AssuranceClass.Optimistic)`. For batched STARK or GKR aggregation, `evidence` ABI-encodes `(bytes32 batchId, bytes32[] merkleProof)` (`(3 + 10) * 32 = 416` bytes for depth `10` covering `N = 1,024` claims, costing `~5,912` to `6,656` EIP-2028 calldata gas plus `~3,600` `keccak256` and loop execution gas): `verifyInference(claimDigest, evidence)` checks Merkle membership against `settledBatches[batchId]` via `STATICCALL` and returns `(true, AssuranceClass.ValidityProof)`.

```solidity
enum SettlementStatus {
    None,       // 0: unknown claim
    Pending,    // 1: staged / in challenge window
    Disputed,   // 2: invalidated by fraud proof or challenge
    Settled     // 3: finalized and ready for `verifyInference`
}

interface IAsyncInferenceVerifier is IInferenceVerifier {
    event InferenceSettlementInitiated(
        bytes32 indexed claimDigest,
        AssuranceClass indexed targetAssurance,
        uint64 resolvesAt,
        bytes32 settlementRef
    );

    event InferenceClaimSettled(
        bytes32 indexed claimDigest,
        AssuranceClass indexed assurance,
        bytes32 indexed settlementRef
    );

    event InferenceClaimDisputed(
        bytes32 indexed claimDigest,
        address indexed challenger,
        bytes32 reasonRef
    );

    /// @notice Queries settlement progress for `claimDigest` (given optional `evidence` such as a batch proof).
    function getSettlementStatus(
        bytes32 claimDigest,
        bytes calldata evidence
    ) external view returns (SettlementStatus status, AssuranceClass assurance, uint64 finalizedAt);
}
```

### 4.3 End-to-end route mapping summary

| Backend pattern | Step 1 (offchain or staging) | Step 2 (`verifyInference` calldata `evidence`) | `AssuranceClass` returned | Consumer `gracePeriod` requirement |
| :--- | :--- | :--- | :--- | :--- |
| Direct SNARK (EZKL Halo2 or Circom Groth16) | Single offchain prove (`seconds` to `minutes`). | Raw Groth16 (`256 B`) or Plonk (`~1 KiB`) proof. | `ValidityProof` (`1`) | Proving latency plus L1 inclusion (`~1 - 15 min`). |
| zkVM wrapper (Sekisho R1: FlashProve with SP1 or RISC Zero) | Native ML prove (`18.78 MB`), then zkVM guest runs `cp_verify`, then Groth16 wrap (`minutes` to `~1 hr`). | `260 B` zkVM Groth16 seal (`vkey` pinned in adapter). | `WrappedValidityProof` (`2`) | ML prove plus zkVM wrap latency (`~15 min - 2 hr`). |
| Batched STARK or GKR aggregator (SHARP or STWO batch) | `N` ML proofs aggregated offchain; 1 batch STARK (`~3M-5M` gas) settles `batchRoot` on `AsyncVerifier`. | `abi.encode(batchId, merkleProof)` (`416 B` for `N = 1,024`, depth `10`). | `ValidityProof` (`1`) or `WrappedValidityProof` (`2`) | Batch aggregation window (`~15 min - 4 hr`). |
| Optimistic ML or blob fraud proof (AVS or bisection) | Asserter calls `AsyncVerifier` with bond and `BLOBHASH`; waits `challengePeriod` (`< 18.2 days`, e.g., `1 - 7 days`). | Empty `""` (reads finalized `SettlementRecord` via `SLOAD`). | `Optimistic` (`3`) | Exceeds `challengePeriod` (fits slow governance or treasury gates, not instant withdrawals). |
| Hardware enclave (`TeeAttested`) | Enclave quote registered onchain; enclave runs verifier or model and signs `claimDigest` (P-256 or secp256k1). | `65 B` `ecdsa` or `160 B` P-256 payload plus enclave ID (`EIP-7951` `6,900` gas). | `TeeAttested` (`4`) | Sub-block (`~12 - 36 s`). |
| Registered signer (`SignerAttested`, Sekisho R2) | Service runs `cp_verify` offchain and signs EIP-712 `claimDigest`. | `65 B` EIP-712 `ecdsa` signature (`ecrecover` `3,000` gas). | `SignerAttested` (`5`) | Sub-block (`~12 - 36 s`). |

### 4.4 Hard systems open challenges to state plainly in the ERC

To maintain strict engineering honesty (`AGENTS.md` claims discipline, `PRD.md` section 9), the ERC's `Motivation`, `Rationale`, and `Security Considerations` sections should state five open boundaries directly.

Execution soundness does not imply model accuracy or resistance to adversarial inputs. A valid proof shows only that `outputCommitment` resulted from evaluating `modelCommitment` on `inputCommitment` under `policyCommitment`. When weights are public (as with Llama 4 Maverick in Sekisho), an adaptive attacker can test candidate inputs offline until finding an input that triggers a `CLEAN` verdict. Proof-gated contracts still need rate limits, bounded value at risk, or human dispute backstops for flagged or anomalous flows.

Fast native ML proof systems trade proof size against TCB size. Sumcheck, GKR, and FlashProve provers emit `10 MB` to `27 MB` proofs that exceed Ethereum's `128 KiB` mempool cap and EIP-7825's `16,777,216`-gas transaction limit. Compressing them via a RISC-V zkVM and BN254 Groth16 fits `~270k` to `350k` L1 gas, at the cost of adding zkVM circuit soundness, C or Rust to RISC-V verifier equivalence, a Groth16 trusted setup, and non-post-quantum BN254 assumptions to the TCB.

Floating-point non-determinism separates standard ML inference from verifiable inference. Standard GPU inference uses non-associative floating-point reductions (FP16, BF16, FP8) whose outputs vary across tensor-core tile sizes, batch sizes, and driver versions. Verifiable inference requires either quantized integer or fixed-point circuits (EZKL, STWO) or exact-match token verification tolerances (`policyCommitment`), which can diverge from unquantized floating-point benchmarks unless evaluated on the exact quantized encoding (`SPEC.md` section 2.3 item 3).

Weight commitments trade one-time setup time against weight privacy. Committing to a 400B-parameter model (`~400 GB` to `800 GB` of weights) takes about `39` minutes on an H100 in FlashProve (`ARCHITECTURE.md` section 5) and happens once per model version when weights are public. Proving zero-knowledge privacy over private weights on every inference scales prover memory and latency with total parameter count unless weights sit in pre-committed polynomial or homomorphic commitments shared across requests.

Proving latency precludes single-block atomic execution for large models. While `TeeAttested` and `SignerAttested` routes settle in seconds, `ValidityProof` and `WrappedValidityProof` routes for billion-parameter models take tens of seconds to tens of minutes on GPU hosts. Calling a model and acting on its proof in a single 12-second Ethereum slot is impossible on L1; proof-gated consumers must use a two-transaction queue-then-prove state machine with an explicit liveness fallback.
