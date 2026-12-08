# Fellowship of Ethereum Magicians starter post

Discourse posting metadata (do not paste this block into the post body):

- Title: `ERC-TBD: Verifiable Inference and Action Gating`
- Category: `ERCs`
- Tags: `erc`, `zkml`, `verifiable-compute`, `ai`, `security`

## Post body

While building [Sekisho](https://github.com/Lucid-Computing/sekisho), a proof-gated withdrawal checkpoint for an L1 rollup bridge, I realized Ethereum has no shared contract interface for verifying offchain ML inference. Contracts are starting to use model outputs to screen bridge withdrawals, gate [ERC-7579](https://eips.ethereum.org/EIPS/eip-7579) smart account executions, settle agentic escrows, and back [ERC-8004](https://eips.ethereum.org/EIPS/eip-8004) validation modules. Right now every team either trusts an offchain signer or writes one-off glue for a single proof system.

I drafted this ERC ([`viag-erc`](https://github.com/AbdelStark/viag-erc)) to define a small verification boundary that does not lock contracts into a specific model or proving system. I am posting it here to work through the design with Gabriel Fior (`@gabrielfior`) and anyone building zkML, zkVM, optimistic ML, TEE, or agent protocols.

### Where existing proposals fall short

[ERC-7007](https://eips.ethereum.org/EIPS/eip-7007) (`Final`) is built around ERC-721 minting. Its `verify(bytes prompt, bytes aigcData, bytes proof) returns (bool)` signature leaves out `modelCommitment`, any numerical or decoding `policyCommitment`, and replay `context`. Passing raw prompt and output bytes scales calldata linearly with length, and returning one boolean hides whether verification came from a validity proof or an optimistic assertion.

[ERC-8004](https://eips.ethereum.org/EIPS/eip-8004) (`Draft`) covers agent identity, reputation, and validation coordination. Its `validationResponse` records a `0` to `100` `uint8` score from `validatorAddress` while leaving the cryptographic check behind `validatorAddress` open. This draft supplies that verification and action-gating layer underneath ERC-8004 validators.

Closer to direct verification, [ERC-7992](https://eips.ethereum.org/EIPS/eip-7992) (`Draft`) binds model commitments to SNARK-specific `circuitHash` and `vkHash` fields, exposes an owner-mutable `updateModel` that can swap parameters under an active model ID, and assumes synchronous proof submission. Open [PR #1771](https://github.com/ethereum/ERCs/pull/1771) (`ERC-8274`) separates out stateless verification, but it packs model and policy rules into unstructured `bytes metadata`, relies on free-form `proofSystem()` strings, and skips async settlement along with consumer liveness and timelock rules.

### Mainnet constraints

In Sekisho we looked at what it takes to bring a frontier-model inference proof onchain. [FlashProve](https://github.com/anthropics/FlashProve/tree/9e2bdd8ff5bf9c62f18263d7dac189b0400b260c) proves exact-match greedy token outputs for Llama 4 Maverick (400B MoE) on a single H100 GPU, emitting an `18.78 MB` (`18,780,000`-byte) proof that takes `~21` seconds and `3.53 GB` of RAM to verify on one CPU thread. [Lagrange DeepProve](https://github.com/Lagrange-Labs/deep-prove) produces `~10.7 MiB` proofs for GPT-2 and `~27 MiB` for Gemma 3 at `512` tokens. Put those sizes next to Ethereum mainnet limits and a single synchronous verification interface breaks down fast.

Calldata hits hard gas and size ceilings first. [EIP-2028](https://eips.ethereum.org/EIPS/eip-2028) prices calldata at `4` gas per zero byte and `16` gas per non-zero byte. [EIP-7623](https://eips.ethereum.org/EIPS/eip-7623) adds a floor of `10` gas per token (`tokens = zero_bytes + 4 * nonzero_bytes`), which comes out to `40` gas per non-zero byte whenever execution gas falls below `24 * nonzero_bytes + 6 * zero_bytes`. Combine that with [EIP-7825](https://eips.ethereum.org/EIPS/eip-7825)'s `2^24 = 16,777,216` single-transaction gas cap and one transaction holds at most `418,905` non-zero calldata bytes (`409.09 KiB`). Public `devp2p` gossip already drops RLP transactions above `131,072` bytes (`128 KiB`), and [EIP-7934](https://eips.ethereum.org/EIPS/eip-7934) caps RLP execution blocks at `8 MiB`. Posting an `18.78 MB` proof in calldata would burn `187.8M` gas even if every byte were zero (`11.19x` EIP-7825), or `751.2M` gas if non-zero (`44.78x`), before a single opcode runs.

[EIP-4844](https://eips.ethereum.org/EIPS/eip-4844) and [EIP-7594](https://eips.ethereum.org/EIPS/eip-7594) blobs do not give you direct EVM verification either. Each blob holds `4,096` BLS12-381 elements (`131,072` B gross, `126,976` B at `31` B/element, max `6` blobs/tx) and prunes after `4,096` epochs (`1,572,864` s, or `18.20` days). `BLOBHASH` (`0x49`) exposes only a 32-byte commitment, and opening all `4,096` elements through the KZG point evaluation precompile (`0x0a`, `50,000` gas per call) would cost `204,800,000` gas (`12.21x` EIP-7825). Blobs fit optimistic bisection data availability within `< 18.20` days or batched KZG-to-SNARK equivalence, not direct Solidity verification loops.

Floating-point math creates a separate failure mode. IEEE 754 matrix multiplications on GPUs are not associative across thread tiles and batch sizes. If quantization scales, lookup bit-widths ([EZKL](https://github.com/zkonduit/ezkl)), or greedy exact-match decoding rules (FlashProve) stay outside the claim digest, two verifiers can disagree on the same `(model, input, output)` tuple.

Proving is also slow, and provers can go offline. Direct circuits, [Modulus Remainder](https://eprint.iacr.org/2026/1038) GKR proofs, [Giza LuminAIR](https://github.com/gizatechxyz/luminair) Circle STARKs, [ORA opML](https://arxiv.org/abs/2401.17555) assertions, and recursive [Succinct SP1](https://github.com/succinctlabs/sp1-contracts) or [RISC Zero](https://github.com/risc0/risc0-ethereum) Groth16 wrappers take seconds to GPU-hours against `12`-second Ethereum slots. Any offchain prover can stall or censor verdicts it does not like.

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

### The design

#### 1. Canonical `InferenceClaim` and `claimDigest`

A consumer contract does not ask a verifier what was proved. It builds the expected `claimDigest` from its own state and asks whether `evidence` establishes it:

```solidity
struct InferenceClaim {
    bytes32 modelCommitment;
    bytes32 inputCommitment;
    bytes32 outputCommitment;
    bytes32 policyCommitment;
    bytes32 context;
}
```

Hashing these five `bytes32` commitments with `INFERENCE_CLAIM_TYPEHASH` (`192` B, `66` gas `KECCAK256`) matches [EIP-712](https://eips.ethereum.org/EIPS/eip-712) `hashStruct(claim)` byte for byte. Hardware wallets, [ERC-1271](https://eips.ethereum.org/EIPS/eip-1271) multisigs, and enclave signers can sign all five named commitments directly with no double-hashing. For `context`, single-use actions bind `block.chainid`, `consumer`, and `actionId` via `actionContext(consumer, actionId)` (`54` gas `KECCAK256`), while reusable content-addressed inferences (such as scoring immutable contract bytecode once) set `context = bytes32(0)`.

Keeping `bytes32 claimDigest` at the interface boundary runs into prime scalar field limits: `81.10%` of uniform 256-bit `keccak256` digests exceed the BN254 scalar modulus (`~2^253.60`), and `54.72%` exceed BLS12-381 `r` (`~2^254.86`). The spec handles this with canonical 128-bit limb splitting (`toFieldLimbs128`), which adds `+6,150` gas on BN254 Groth16. Small quantized Halo2-KZG classifiers can also skip in-circuit `keccak256` (`~15,000` rows) by passing `(claim, publicInputElements, publicOutputElements, snarkProof)` inside `evidence`. The Solidity adapter checks `hashClaim(claim) == claimDigest`, hashes the native field elements onchain, and passes them to the SNARK verifier.

#### 2. Explicit `AssuranceClass`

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

Splitting `ValidityProof` from `WrappedValidityProof` reflects a real expansion of the trusted computing base. Running a C++ or Rust inference verifier inside a RISC-V zkVM adds cross-compilation equivalence, zkVM ISA soundness, and the outer Groth16 setup and BN254 assumptions on top of the inner proof system. Giving `TeeAttested` and `SignerAttested` their own values stops an attestation from ever passing as a validity proof. Consumers check acceptable classes with a single bitmask, always keeping bit `0` (`Unverified`) cleared.

#### 3. Synchronous `STATICCALL` core and optional async settlement

```solidity
interface IInferenceVerifier is IERC165 {
    function verifyInference(
        bytes32 claimDigest,
        bytes calldata evidence
    ) external view returns (bool valid, AssuranceClass assurance);

    function supportedAssuranceClasses() external view returns (uint8 mask);
}
```

`IInferenceVerifier` (`0x3479cc03`, [ERC-165](https://eips.ethereum.org/EIPS/eip-165)) runs over `STATICCALL`, which blocks verifier reentrancy and keeps Groth16, Plonk, and EIP-712 checks stateless. When proofs cannot settle in one transaction, `IAsyncInferenceVerifier` (`0x5f497785`) handles multi-megabyte proofs, EIP-4844 blob assertions, challenge windows, and SHARP/STWO-style batch aggregators through `initiateSettlement` and `getSettlementStatus`. Finalized claims still read through the same `verifyInference` call, either with a single `SLOAD` on empty `evidence` or with `416`-byte ABI-encoded Merkle inclusion witnesses for `1,024`-claim trees. Consumer contracts stay identical whether the backend is synchronous or asynchronous.

#### 4. Proof-gated consumer safety (`IInferenceActionGate`, `0x3aa454ab`)

Proof verification is only half the job when a contract gates bridge withdrawals or smart account executions on offchain inference. `IInferenceActionGate` turns four state-machine rules we needed in Sekisho into an optional interface:

- Queueing snapshots `inputCommitment` from contract state and reserves queued liabilities, so intra-block balance shifts, split drains, and BPE tokenization quirks cannot skew what the model evaluates.
- `settleAction(actionId, output, evidence)` is permissionless before `deadline = queuedAt + gracePeriod`, with replay protection keyed on `actionId` state or `claimDigest` rather than malleable proof bytes.
- After `deadline`, anyone can call `triggerFallback(actionId)` (preserving at least `minReviewPeriod` on review locks), so a crashed or censoring GPU prover can never freeze user funds permanently.
- Updates to the verifier, model, or policy require `configDelay > 0` and increment `configEpoch`, keeping already-queued actions bound to the config active when they entered the queue.

### What an inference proof does not prove

A valid `InferenceClaim` proof only tells you the committed model produced that output from that input under that numerical policy. It says nothing about statistical recall or precision, whether onchain features capture every exploit vector, or whether an attacker with public weights tested candidate transactions offline until finding one that scores clean. In Sekisho's bridge gate, the model only controls withdrawal speed: `CLEAN` pays out right away, while `SUSPICIOUS` or prover silence triggers a 7-day human review lock. The model never holds unconditional custody.

### Open questions for feedback

1. Verifier builders (EZKL, SP1, RISC Zero, DeepProve, Remainder, Giza, ORA, TEE providers): does `(bytes32 claimDigest, bytes calldata evidence) -> (bool valid, AssuranceClass assurance)` fit your onchain verifier without extra adapter storage?
2. Should slashable restaked operator committees without a pre-settlement fraud-proof window stay under `SignerAttested (5)`, or get their own `StakeAttested` enum value separate from `Optimistic (3)`?
3. For ERC-8004 validator authors and ERC-7579 hook authors: should optional `IInferenceActionGate` live inside this ERC alongside `IInferenceVerifier`, or move into a companion ERC?
4. When an ERC-8004 `validatorAddress` wraps `IInferenceVerifier`, is storing `claimDigest` in `responseHash` and `bytes32(uint256(assurance))` in `tag` enough for indexers, or should `tag` pack `(uint8 assurance, address verifier, bytes11 policyPrefix)`?
5. Are there confidential zkML action-gating cases where even a 1-byte branching selector in `settleAction(actionId, bytes output, bytes evidence)` leaks too much, making a commitment-only overload necessary?
