# Fellowship of Ethereum Magicians starter post

Discourse posting metadata (do not paste this block into the post body):

- Title: `ERC-TBD: Verifiable Inference and Action Gating`
- Category: `ERCs`
- Tags: `erc`, `zkml`, `verifiable-compute`, `ai`, `security`

## Post body

While building [Sekisho](https://github.com/Lucid-Computing/sekisho), a proof-gated withdrawal checkpoint for an L1 rollup bridge, I ran into a gap in our current application layer. Smart contracts are starting to consume offchain machine learning verdicts to screen bridge withdrawals, gate [ERC-7579](https://eips.ethereum.org/EIPS/eip-7579) smart account executions, settle agentic escrows, and back [ERC-8004](https://eips.ethereum.org/EIPS/eip-8004) validation modules. Right now every team either trusts an offchain signer or writes one-off adapter glue specific to a single proof system.

I am kicking off this Draft ERC ([companion repository `viag-erc`](https://github.com/AbdelStark/viag-erc)) to standardize a small, model-agnostic and proving-system-agnostic verification boundary on Ethereum, and inviting Gabriel Fior (`@gabrielfior`) alongside builders across zkML, zkVM, optimistic ML, TEE, and agent protocols to shape the specification together.

### Where existing proposals fall short

- [ERC-7007](https://eips.ethereum.org/EIPS/eip-7007) (`Final`) is coupled to ERC-721 minting. Its `verify(bytes prompt, bytes aigcData, bytes proof) returns (bool)` signature omits `modelCommitment`, numerical/decoding `policyCommitment`, and replay `context`, scales calldata linearly with prompt and output length, and collapses validity proofs and optimistic assertions behind one boolean.
- [ERC-8004](https://eips.ethereum.org/EIPS/eip-8004) (`Draft`) standardizes agent identity, reputation, and validation coordination. Its `validationResponse` function records a `0` to `100` `uint8` score from `validatorAddress` while intentionally leaving the cryptographic check underneath `validatorAddress` open. Our proposal supplies that verification and action-gating layer underneath ERC-8004 validators.
- [ERC-7992](https://eips.ethereum.org/EIPS/eip-7992) (`Draft`) ties model commitments to SNARK `circuitHash` and `vkHash` fields, exposes an owner-mutable `updateModel` method that can swap parameters under an active model ID, and assumes synchronous proof submission. Open [PR #1771](https://github.com/ethereum/ERCs/pull/1771) (`ERC-8274`) decouples stateless verification, though it packs model and policy rules into unstructured `bytes metadata`, exposes free-form string labels (`proofSystem()`), and omits asynchronous settlement and consumer liveness/timelock rules.

### Hard L1 constraints we had to design around

In Sekisho we tested what happens when you try to bring a real frontier-model inference proof onchain. [FlashProve](https://github.com/anthropics/FlashProve/tree/9e2bdd8ff5bf9c62f18263d7dac189b0400b260c) proves exact-match greedy token outputs for Llama 4 Maverick (400B MoE) on a single H100 GPU, producing an `18.78 MB` (`18,780,000`-byte) proof that takes `~21` seconds and `3.53 GB` RAM to check on one CPU thread. [Lagrange DeepProve](https://github.com/Lagrange-Labs/deep-prove) emits `~10.7 MiB` proofs for GPT-2 and `~27 MiB` for Gemma 3 at `512` tokens. Putting those numbers next to current Ethereum mainnet limits makes single-pattern interfaces untenable:

1. Calldata gas and size ceilings. Under [EIP-2028](https://eips.ethereum.org/EIPS/eip-2028) (`4` gas/zero byte, `16` gas/non-zero byte) and [EIP-7623](https://eips.ethereum.org/EIPS/eip-7623)'s floor (`10` gas per token where `tokens = zero_bytes + 4 * nonzero_bytes`, charging `40` gas/non-zero byte whenever execution gas sits below `24 * nonzero_bytes + 6 * zero_bytes`), paired with [EIP-7825](https://eips.ethereum.org/EIPS/eip-7825)'s `2^24 = 16,777,216` single-transaction gas cap, one transaction can carry at most `418,905` non-zero calldata bytes (`409.09 KiB`). Public `devp2p` transaction gossip drops RLP transactions above `131,072` bytes (`128 KiB`), and [EIP-7934](https://eips.ethereum.org/EIPS/eip-7934) caps RLP execution blocks at `8 MiB`. Posting an `18.78 MB` proof in calldata would cost `187.8M` gas if all bytes were zero (`11.19x` EIP-7825) and `751.2M` gas if non-zero (`44.78x` EIP-7825) before executing a single opcode.
2. [EIP-4844](https://eips.ethereum.org/EIPS/eip-4844) and [EIP-7594](https://eips.ethereum.org/EIPS/eip-7594) blobs. One blob holds `4,096` BLS12-381 elements (`131,072` B gross, `126,976` B at `31` B/element, max `6` blobs/tx) and prunes after `4,096` epochs (`1,572,864` s = `18.20` days). `BLOBHASH` (`0x49`) exposes only a 32-byte commitment, and opening all `4,096` elements via the KZG point evaluation precompile (`0x0a`, `50,000` gas/call) would cost `204,800,000` gas (`12.21x` EIP-7825). Blobs work for optimistic bisection data availability (within `< 18.20` days) and batched KZG-to-SNARK equivalence, never direct Solidity loops.
3. Floating-point non-determinism. IEEE 754 matrix multiplications on GPUs are non-associative across thread tiles and batch sizes. Unless quantization scales, lookup bit-widths ([EZKL](https://github.com/zkonduit/ezkl)), or greedy exact-match decoding rules (FlashProve) are bound inside the claim digest, two verifiers can disagree on the same `(model, input, output)` tuple.
4. Proving latency and censorship. Generating a direct circuit proof, a [Modulus Remainder](https://eprint.iacr.org/2026/1038) GKR proof, a [Giza LuminAIR](https://github.com/gizatechxyz/luminair) Circle STARK, an [ORA opML](https://arxiv.org/abs/2401.17555) assertion, or a recursive [Succinct SP1](https://github.com/succinctlabs/sp1-contracts) / [RISC Zero](https://github.com/risc0/risc0-ethereum) Groth16 wrapper takes seconds to GPU-hours against `12`-second Ethereum slots. Provers can also go offline or censor unfavorable verdicts.

Here is how current verification routes compare on L1 (`100%` non-zero payload bytes, `tokens = 4 * N`, `txGas = 21,000 + max(4 * tokens + exec, 10 * tokens)` before outer ABI framing):

| Payload or route | Bytes (`N`) | EIP-2028 gas | EIP-7623 floor | Typical `exec` gas | Total L1 tx gas | Synchronous L1 calldata viable? |
| :--- | ---: | ---: | ---: | ---: | ---: | :--- |
| EIP-712 `SignerAttested` / `TeeAttested` ([EIP-7951](https://eips.ethereum.org/EIPS/eip-7951) `6,900` gas or `ecrecover`) | `65` | `1,040` | `2,600` | `8,000 - 30,000` | `30,040 - 52,040` | Yes (`SignerAttested` / `TeeAttested`) |
| BN254 Groth16 (`ValidityProof` or zkVM `WrappedValidityProof`) | `256` | `4,096` | `10,240` | `195,000 - 325,000` | `220,096 - 350,096` | Yes (`k = 4` pairing = `181,000` gas) |
| BN254 Plonk / Halo2-KZG (`ValidityProof`, e.g. EZKL) | `1,024` | `16,384` | `40,960` | `290,000 - 900,000` | `327,384 - 937,384` | Yes (`exec >= 24,576`, EIP-2028 applies) |
| Small transparent STARK | `32,768` | `524,288` | `1,310,720` | `1,200,000 - 3,000,000` | `1,745,288 - 3,545,288` | Borderline per single claim |
| Mempool-ceiling STARK (`128 KiB` `txMaxSize`) | `131,072` | `2,097,152` | `5,242,880` | `2,500,000 - 5,000,000` | `5,263,880 - 7,118,152` | Batch amortization only |
| `1 MiB` GKR or STARK transcript | `1,048,576` | `16,777,216` | `41,943,040` | N/A | Exceeds `16,777,216` cap (`2.50x`) | No; wrapper or `IAsyncInferenceVerifier` |
| `10 MiB` LLM sumcheck proof (e.g. DeepProve GPT-2) | `10,485,760` | `167,772,160` | `419,430,400` | N/A | Exceeds `16,777,216` cap (`25.00x`) | No; wrapper or `IAsyncInferenceVerifier` |
| `18.78 MB` LLM sumcheck proof (FlashProve Maverick) | `18,780,000` | `300,480,000` | `751,200,000` | N/A | Exceeds `16,777,216` cap (`44.78x`) | No; wrapper or `IAsyncInferenceVerifier` |

### Four-part design of the ERC

#### 1. Canonical `InferenceClaim` and [EIP-712](https://eips.ethereum.org/EIPS/eip-712) `claimDigest`

A consumer contract never asks a verifier "what was proved?" Instead, the consumer computes the expected `claimDigest` from its own state and asks whether `evidence` establishes it:

```solidity
struct InferenceClaim {
    bytes32 modelCommitment;
    bytes32 inputCommitment;
    bytes32 outputCommitment;
    bytes32 policyCommitment;
    bytes32 context;
}
```

Hashing all five `bytes32` commitments with `INFERENCE_CLAIM_TYPEHASH` (`192` B = `66` gas `KECCAK256`) matches EIP-712 `hashStruct(claim)` byte for byte, so hardware wallets, [ERC-1271](https://eips.ethereum.org/EIPS/eip-1271) multisigs, and enclave signers sign all five named commitments directly with zero double-hashing. `context` supports two modes: `actionContext(consumer, actionId)` (`54` gas `KECCAK256` binding `block.chainid`, `consumer`, and `actionId`) for single-use actions, and `bytes32(0)` for reusable content-addressed inferences (such as scoring immutable contract bytecode once).

Because `81.10%` of uniform 256-bit `keccak256` digests exceed the BN254 scalar field modulus (`~2^253.60`) and `54.72%` exceed BLS12-381 `r` (`~2^254.86`), the ERC keeps `bytes32 claimDigest` at the interface boundary and provides canonical 128-bit limb splitting (`toFieldLimbs128`, costing `+6,150` gas on BN254 Groth16). Small quantized Halo2-KZG classifiers that avoid in-circuit `keccak256` (`~15,000` rows) fit without overhead by passing `(claim, publicInputElements, publicOutputElements, snarkProof)` inside `evidence` so the Solidity adapter verifies `hashClaim(claim) == claimDigest` and hashes the native field elements onchain before calling the SNARK verifier.

#### 2. Machine-readable `AssuranceClass` disclosure

```solidity
enum AssuranceClass {
    Unverified,           // 0: Failed check, unset record, or local test mock
    ValidityProof,        // 1: Direct circuit validity proof of model evaluation
    WrappedValidityProof, // 2: Outer zkVM or recursion proof of an inner inference verifier
    Optimistic,           // 3: Bonded assertion finalized after an unchallenged dispute window
    TeeAttested,          // 4: Hardware enclave signature backed by verified quote
    SignerAttested        // 5: Authorized EOA, multisig, or staked committee signature
}
```

Separating `ValidityProof` from `WrappedValidityProof` records a concrete TCB expansion: wrapping a C++ or Rust inference verifier inside a RISC-V zkVM adds cross-compilation equivalence, zkVM ISA soundness, and outer Groth16 setup/BN254 assumptions on top of the inner proof system. Separating `TeeAttested` and `SignerAttested` ensures an attestation never masquerades as a validity proof. Consumers enforce policy in one bitmask check (always clearing bit `0`, `Unverified`).

#### 3. Synchronous `STATICCALL` core + optional asynchronous settlement

```solidity
interface IInferenceVerifier is IERC165 {
    function verifyInference(
        bytes32 claimDigest,
        bytes calldata evidence
    ) external view returns (bool valid, AssuranceClass assurance);

    function supportedAssuranceClasses() external view returns (uint8 mask);
}
```

`IInferenceVerifier` (`0x3479cc03`, [ERC-165](https://eips.ethereum.org/EIPS/eip-165)) runs via `STATICCALL`, blocking verifier reentrancy and keeping Groth16, Plonk, and EIP-712 checks stateless. For multi-megabyte proofs, EIP-4844 blob assertions, challenge windows, and SHARP/STWO-style batch aggregators, `IAsyncInferenceVerifier` (`0x5f497785`) stages settlements across transactions (`initiateSettlement`, `getSettlementStatus`) and exposes finalized claims through the exact same `verifyInference` function (using a single `SLOAD` on empty `evidence` or `416`-byte ABI-encoded Merkle inclusion witnesses for `1,024`-claim trees). Consumer contracts remain identical across synchronous and asynchronous backends.

#### 4. Proof-gated consumer safety (`IInferenceActionGate`, `0x3aa454ab`)

When a contract gates withdrawals, treasury transfers, or account hooks on offchain inference, proof verification alone is not enough. `IInferenceActionGate` standardizes four state-machine invariants modeled on Sekisho:

- Snapshot `inputCommitment` from contract state (and reserve queued liabilities) when the action is queued so intra-block balance shifts, split drains, and BPE tokenization quirks cannot skew inputs.
- Accept `settleAction(actionId, output, evidence)` from any `msg.sender` before `deadline = queuedAt + gracePeriod`, keying replay on `actionId` state or `claimDigest` rather than malleable proof bytes.
- Provide a permissionless `triggerFallback(actionId)` after `deadline` (preserving at least `minReviewPeriod` on review locks) so a crashed or censoring GPU prover can never permanently freeze user funds.
- Enforce `configDelay > 0` on verifier, model, and policy updates while isolating queued actions by `configEpoch` so governance upgrades never alter in-flight actions.

### What an inference proof does not prove

A valid `InferenceClaim` proves only that a committed model produced a committed output on a committed input under a committed numerical policy. It does not establish statistical recall or precision, prove that contract-state features capture every exploit vector, or stop adaptive adversaries from testing candidate transactions offline against public model weights until finding a clean score. In Sekisho's bridge gate, the model gates withdrawal speed (`CLEAN` pays out immediately; `SUSPICIOUS` or prover silence enters a 7-day human review lock), never unconditional custody.

### Open questions for feedback

1. Verifier builders (EZKL, SP1, RISC Zero, DeepProve, Remainder, Giza, ORA, TEE providers): does `(bytes32 claimDigest, bytes calldata evidence) -> (bool valid, AssuranceClass assurance)` fit your onchain verifier without extra adapter storage?
2. Should slashable restaked operator committees without a pre-settlement fraud-proof window remain under `SignerAttested (5)`, or get a distinct `StakeAttested` enum value separate from `Optimistic (3)`?
3. For ERC-8004 validator authors and ERC-7579 hook authors: do you prefer keeping optional `IInferenceActionGate` inside this single ERC alongside `IInferenceVerifier`, or splitting consumer gating into a companion ERC?
4. When an ERC-8004 `validatorAddress` wraps `IInferenceVerifier`, is recording `claimDigest` in `responseHash` and `bytes32(uint256(assurance))` in `tag` sufficient for indexers, or should `tag` pack `(uint8 assurance, address verifier, bytes11 policyPrefix)`?
5. Are there confidential zkML action-gating use cases where even a 1-byte branching selector in `settleAction(actionId, bytes output, bytes evidence)` leaks too much, warranting a commitment-only overload?
