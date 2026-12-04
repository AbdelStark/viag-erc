# Ethereum EIP/ERC and verifiable inference landscape

Date: 2026-12-03. Scope: EIP-1 and `eipw` linter rules in `ethereum/ERCs`, differentiation against existing and adjacent Ethereum proposals, and empirical metrics for verifiable machine learning inference systems targeting the EVM.

## 1. EIP-1 and `eipw` linter rules for `ethereum/ERCs`

Application-layer proposals live in the `ethereum/ERCs` repository at `ERCS/erc-<number>.md`. Pull requests run the official Rust validator `eipw` configured by `config/eipw.toml`, alongside HTMLProofer.

### 1.1 Preamble fields and strict ordering

The YAML frontmatter block sits at line 1 between triple hyphens (`---`). `eipw` rule `preamble-order` enforces the exact field sequence below. Do not place an `# H1` title after the closing `---`; the first heading after `---` must be `## Abstract`.

```yaml
---
eip: TBD
title: <2 to 44 characters, no final dot, no "standard">
description: <2 to 140 characters, no final dot, no "standard">
author: Abdelhamid Bakhta (@AbdelStark)
discussions-to: https://ethereum-magicians.org/t/<slug>/<id>
status: Draft
type: Standards Track
category: ERC
created: 2026-12-03
requires: 165
---
```

Key `eipw` preamble constraints:

- Inside `ethereum/ERCs`, the YAML key remains `eip:` (confirmed across `erc-7007.md`, `erc-7579.md`, and `erc-8004.md`). Use `TBD` locally until an ERC editor assigns the proposal number.
- `title` (`preamble-len-title`, `preamble-re-title`) takes 2 to 44 characters, forbids the words `"standard"`, `"ERC"`, and `"EIP"` (case-insensitive), and omits a trailing dot.
- `description` (`preamble-len-description`, `preamble-re-description`) takes 2 to 140 characters, forbids `"standard"`, `"ERC"`, and `"EIP"`, and omits a trailing dot.
- `author` (`preamble-author`) takes a comma-separated list formatted as `Full Name (@github_username)` or `Full Name <email>`.
  - Abdelhamid Bakhta co-authored EIP-1559, EIP-3198, and EIP-5988, and authored EIP-3044, EIP-3045, and EIP-3046. Those 2020 to 2022 files record his earlier GitHub username, `Abdelhamid Bakhta (@abdelhamidbakhta)`. His active GitHub account today is `@AbdelStark`. Because `ethereum/ERCs` review bots check active GitHub handles for author approval rights, new proposals must use `Abdelhamid Bakhta (@AbdelStark)`.
  - Gabriel Fior (AI Research Engineer, Ethereum Foundation dAI team) uses GitHub username `@gabrielfior`. No existing EIP or ERC lists him yet. When added as co-author, the header line becomes `author: Abdelhamid Bakhta (@AbdelStark), Gabriel Fior (@gabrielfior)`.
- `discussions-to` (`preamble-discussions-to`) must point to a thread URL on `https://ethereum-magicians.org/t/...`.
- `requires` (`preamble-requires`, `markdown-link-status`) takes comma-separated proposal numbers sorted in ascending numerical order with a single space after each comma (for example, `165` or `165, 712`). List only proposals that an implementer must read to implement this specification. Every required proposal must have a status at least as mature as the current proposal (`Final` dependencies such as `165` and `712` pass at every stage).

### 1.2 Mandatory section names and canonical order

`eipw` rules `markdown-req-section` and `markdown-order-section` enforce exact H2 (`##`) section names and order:

1. `## Abstract` (required): Technical summary (~200 words) of what the specification defines, with no background advocacy.
2. `## Motivation` (recommended, checked for order): Concrete failure modes of existing contracts and proposals, with no marketing claims.
3. `## Specification` (required): Normative syntax, interfaces, data structures, and state semantics.
4. `## Rationale` (required): Technical justification for internal design choices (struct fields, digest encoding, sync vs async split) and rejected alternatives.
5. `## Backwards Compatibility` (required when touchpoints exist; include explicitly): Interaction with ERC-165, EIP-712, ERC-7007, and ERC-8004.
6. `## Test Cases` (optional in `Draft`; if included, must sit strictly between `Backwards Compatibility` and `Reference Implementation`).
7. `## Reference Implementation` (optional; if included, must sit strictly between `Test Cases` or `Backwards Compatibility` and `Security Considerations`).
8. `## Security Considerations` (required): Detailed threat analysis, trust boundaries, replay risks, liveness hazards, and numerical edge cases.
9. `## Copyright` (required): Must contain the exact waiver string below.

Exact copyright section required by `eipw`:

```markdown
## Copyright

Copyright and related rights waived via [CC0](../LICENSE.md).
```

### 1.3 Normative keywords (RFC 2119 and RFC 8174)

Place this exact sentence at the start of `## Specification` (`markdown-link-first` requires linking both RFCs on first mention):

```markdown
The key words "MUST", "MUST NOT", "REQUIRED", "SHALL", "SHALL NOT", "SHOULD", "SHOULD NOT", "RECOMMENDED", "NOT RECOMMENDED", "MAY", and "OPTIONAL" in this document are to be interpreted as described in [RFC 2119](https://www.rfc-editor.org/rfc/rfc2119) and [RFC 8174](https://www.rfc-editor.org/rfc/rfc8174).
```

### 1.4 Strict external link and cross-reference rules

`eipw` enforces strict anti-link-rot rules governed by EIP-5757 (`Process for Approving External Resources`) and `markdown-rel-links`:

- Arbitrary `https://` links inside the markdown body fail CI. Links to `github.com` repositories, pull requests, issues, `arxiv.org` preprints, `ethereum-magicians.org` threads, block explorers, and vendor documentation (FlashProve, EZKL, Succinct, RISC Zero, Lagrange, ORA) are rejected in [`erc/erc-draft.md`](../erc/erc-draft.md). Put all external benchmarks, papers, and repository links in [`erc/companion-notes.md`](../erc/companion-notes.md).
- Only external origins whitelisted under EIP-5757 in `eipw.toml` (providing immutable revision identifiers, 10+ years of archival stability, and free access) pass CI. Safe origins include `https://www.rfc-editor.org/rfc/rfc<N>` and `https://www.w3.org/TR/...`. Refer to IEEE 754 floating-point arithmetic in plain text (`IEEE 754`) rather than linking to paywalled IEEE URLs, which violate EIP-5757's free-access rule.
- Application-layer proposals must use the hyphenated prefix `ERC-N` (`ERC-165`, `ERC-721`, `ERC-1271`, `ERC-3668`, `ERC-7007`, `ERC-7579`, `ERC-8004`) per `markdown-re-erc-dash`. Core, Interface, and Networking proposals must use `EIP-N` (`EIP-196`, `EIP-197`, `EIP-712` [Interface track], `EIP-2028`, `EIP-4844`, `EIP-7623`, `EIP-7825`).
- The first mention of any merged EIP or ERC in the body must be a relative link to `./eip-<N>.md` (for example, `[ERC-<N>](./eip-<N>.md)` (for example, `ERC-165`), `EIP-712`, `ERC-7007`). Subsequent mentions use unlinked plain text (`ERC-165`).
- Never write an unmerged proposal number such as `ERC-8274` (currently open PR `#1771` in `ethereum/ERCs`) in [`erc/erc-draft.md`](../erc/erc-draft.md). Writing `ERC-8274` triggers `markdown-link-first`, which demands `./eip-8274.md`, which then fails HTMLProofer because the file is not merged in `master`. Keep numbered comparisons to unmerged PRs in [`erc/companion-notes.md`](../erc/companion-notes.md). Linking a merged `Draft` proposal (such as `ERC-8004` or `ERC-7992`) inside [`erc/erc-draft.md`](../erc/erc-draft.md) passes while our proposal is `Draft`, though `markdown-link-status` blocks advancing past `Draft` unless those links are removed or those proposals also advance.

## 2. Existing and adjacent ERCs and EIPs

### 2.1 ERC-7007: verifiable AI-generated content token (`Final`)

ERC-7007 extends ERC-721 and ERC-165 to bind AI-generated content (`aigcData`) to NFT `tokenId` values. Its core interface (`IERC7007`) and optional extensions (`IERC7007Enumerable` `0xfa1a557a`, `IERC7007Updatable` `0x3f37dce2`) define:

```solidity
interface IERC7007 is IERC165 {
    event AigcData(uint256 indexed tokenId, bytes prompt, bytes aigcData, bytes proof);

    function addAigcData(
        uint256 tokenId,
        bytes calldata prompt,
        bytes calldata aigcData,
        bytes calldata proof
    ) external;

    function verify(
        bytes calldata prompt,
        bytes calldata aigcData,
        bytes calldata proof
    ) external view returns (bool);
}
```

Six structural limits prevent ERC-7007 from serving general verifiable inference or proof-gated contract actions:

1. Every compliant contract must inherit `ERC-721`. Bridge gates, vaults, lending risk modules, smart account hooks, and escrow evaluators are not NFT collections.
2. `verify(prompt, aigcData, proof)` omits `modelCommitment`. Callers cannot pass or pin which model weights or verifier key must accept the proof, and upgrades or multi-model registries cannot be distinguished at the interface boundary.
3. Machine learning outputs depend on quantization format, fixed-point scale, tokenizer template, and decoding rule (such as greedy argmax exact-match vs temperature sampling or clipped-gap). ERC-7007 has no `policyCommitment` field.
4. `verify` takes only `(prompt, aigcData, proof)` with no `context` parameter. Unless developers embed custom chain IDs, contract addresses, and action nonces inside raw `prompt` bytes, a valid proof replays across contracts and chains.
5. Passing full `bytes calldata prompt` and `bytes calldata aigcData` into `verify` scales calldata linearly with context window size instead of checking compact `bytes32` commitments computed from contract state or offchain payloads.
6. ERC-7007 folds zkML validity proofs and opML challenge-window assertions behind one `bool` return (using `IERC7007Updatable` to mutate `aigcData` mid-challenge). Ethereum Magicians critiques point out that opaque `bytes proof` without verifier decoupling or route disclosure creates $N \times M$ adapter glue and prevents high-value contracts from rejecting attested or unfinalized optimistic claims. It also lacks async receipt patterns for multi-megabyte proofs and liveness fallbacks when provers stall.

### 2.2 ERC-8004: agent identity, reputation, and validation registries (`Draft`)

Authored by Marco De Rossi (MetaMask), Davide Crapis (Ethereum Foundation), Jordan Ellis (Google), and Erik Reppel (Coinbase), ERC-8004 coordinates cross-organizational agent discovery and reputation through three registries: an ERC-721 Identity Registry (`agentId`, `agentURI`), a Reputation Registry, and a Validation Registry. Its `IValidationRegistry` interface specifies:

```solidity
interface IValidationRegistry {
    function validationRequest(
        address validatorAddress,
        uint256 agentId,
        string calldata requestUri,
        bytes32 requestHash
    ) external;

    function validationResponse(
        bytes32 requestHash,
        uint8 response,
        string calldata responseUri,
        bytes32 responseHash,
        bytes32 tag
    ) external;
}
```

Trust boundary and complementarity with our ERC:

- ERC-8004 eliminates centralized platform lock-in for agent discovery; execution trust still depends on the validator contract behind `validatorAddress`. `validationResponse` checks only `msg.sender == validatorAddress` and records an arbitrary `uint8 response` score (`0` to `100`), an offchain `responseUri`, and a `bytes32 responseHash`.
- ERC-8004 deliberately leaves the cryptographic verification mechanism unspecified. It does not define an `InferenceClaim`, bind `modelCommitment` or `policyCommitment`, verify proofs onchain, expose a machine-readable assurance enum, or gate state transitions with liveness fallbacks.
- Our ERC supplies the onchain verification and proof-gating layer underneath an ERC-8004 `validatorAddress` contract. A smart contract validator registered in ERC-8004 can verify an `InferenceClaim` through our `IERCXXXXVerifier`, enforce a minimum assurance route (for example, `ValidityProof` or `WrappedValidityProof`), and then call `validationResponse(requestHash, 100, uri, claimDigest, bytes32(uint256(route)))`.

### 2.3 Recent verifiable ML drafts: ERC-7992 (`Draft`) and PR #1771 / ERC-8274 (`Unmerged PR`)

Two recent proposals address subsets of zkML verification and warrant explicit comparison in [`erc/companion-notes.md`](../erc/companion-notes.md).

ERC-7992 (*Verifiable ML Model Inference (ZKML)*, `Draft`, July 2025, author: `@aryaethn`, requires `ERC-165`) defines `IERCZKMLRegistry` (`struct ModelCommitment { bytes32 modelHash; bytes32 circuitHash; bytes32 vkHash; bytes4 proofSystemId; string uri; }`, `registerModel`, `updateModel`, `deprecateModel`) and `verifyInference(bytes32 modelId, bytes32 inputCommitment, bytes memory output, bytes memory proof) external`. Four gaps limit its use for proof-gated contracts:

1. `updateModel` allows a model owner to overwrite `ModelCommitment` under an existing `modelId`, creating an immediate rug-pull vector for financial consumers unless commitments are immutable or timelocked by the consumer.
2. `ModelCommitment` hardcodes `circuitHash` and `vkHash`, which fits static SNARK circuits (EZKL, Groth16) but breaks for circuit-free sumcheck provers (FlashProve), optimistic bisection (`opML`), and TEE or EIP-712 attestations.
3. The signature omits `policyCommitment` (numerical and decoding rules) and `context` (chain, contract, and action replay binding).
4. Passing raw `bytes memory output` and synchronous `bytes memory proof` offers no async receipt path for multi-megabyte proofs, no assurance taxonomy, and no proof-gated liveness fallback.

ERC-8274 (*AI Inference Proof Verification Interfaces*, open PR `#1771` in `ethereum/ERCs`, authors: Jimmy Shi, Damon Zwicker, TMerlini, babyblueviper1) defines stateless `IProofVerifier.verify(bytes32 inputHash, bytes32 outputHash, bytes calldata metadata, bytes calldata proof) external view returns (bool)` (plus `proofSystem() returns (string)` and `proofProfile() returns (bytes32)`) and stateful `IAgentVerifier.verify(bytes32 taskId, bytes32 agentId, bytes32 inputHash, bytes32 outputHash, bytes calldata proof) external returns (bool valid, bytes32 verificationDigest)`. Four gaps separate it from our target design:

1. Outer verification is coupled to `agentId`, whereas general proof-gated contracts (bridge gates, vaults, ERC-7579 hooks) evaluate contract state features without an agent NFT.
2. Model and numerical policy configuration sit inside unstructured per-call `bytes calldata metadata` instead of a canonical `InferenceClaim` struct binding `modelCommitment`, `policyCommitment`, and `context`.
3. `proofSystem()` returns free-form strings (`"zk/sp1"`, `"tee/nitro"`) rather than a canonical assurance enum or bitmask that contracts can enforce without string parsing.
4. `IProofVerifier.verify` is strictly synchronous `view`, excluding staged or async settlement for multi-megabyte proofs, blob DA, or challenge windows, and omitting proof-gated safety rules (grace windows, liveness fallbacks, configuration timelocks).

### 2.4 Adjacent agent, account, signature, oracle, and ZK proposals

| Proposal | Title and status | Core interface | Relationship to our ERC |
|---|---|---|---|
| **ERC-165** | Standard Interface Detection (`Final`) | `supportsInterface(bytes4) returns (bool)` (`0x01ffc9a7`) | Normative dependency (`requires: 165`) for sync verifier, async verifier, and optional consumer interfaces. |
| **EIP-712** | Typed structured data hashing and signing (`Final`, Interface) | Domain-separated typed struct digest + ECDSA | Used by `SignerAttested` verifiers to sign `InferenceClaim` digests safely; include in `requires` only if normatively mandated. |
| **ERC-1271** | Contract Signature Validation (`Final`) | `isValidSignature(bytes32, bytes) returns (bytes4)` (`0x1626ba7e`) | Allows multisig or contract attesters to sign claims inside `SignerAttested` verifier adapters. |
| **ERC-3668** | CCIP-Read: Offchain Data Retrieval (`Final`) | `error OffchainLookup(...)` + callback | Optional transport for fetching precomputed proofs during offchain reads; orthogonal to state-changing `submitVerdict` settlement. |
| **ERC-7579** | Minimal Modular Smart Accounts (`Draft`) | `IERC7579Module`, Validators (`type 1`), Hooks (`type 4`) | High-value consumer target: an ERC-7579 Hook or Validator can proof-gate account executions on a verified model verdict. |
| **ERC-8183** | Agentic Commerce Protocol (`Draft`) | `createJob`, `submitWork`, `completeJob`, `rejectJob` | Job-escrow consumer target: an `evaluator` contract can settle escrow payouts using our verifier interface. |
| **ERC-7662** | AI Agent NFT (`Draft`) | `IERC7662 is IERC721` (`getAgentData`) | Asset metadata for agent NFTs; does not verify inference execution or gate contract actions. |
| **ERC-7857** | AI Agents NFT with Private Metadata (`Draft`) | `IERC7857 is IERC721` (`transfer`, `clone`, `authorizeUsage`) | Encrypted weight and memory ownership transfers via TEE or ZKP re-encryption; orthogonal to inference claim verification. |
| **ERC-1922** | zk-SNARK Verifier Standard (`Stagnant`) | `verifyProof(bytes, uint256[], bytes32)` | Legacy Solidity `0.5.x` SNARK-only interface; lacks ML model and policy commitments, async settlement, and route taxonomy. |
| **ERC-8084** | Zero-Knowledge Proof Metadata (`Draft`) | `IZKMetadata` (`publicInputsSchemaURI`, `verificationKeyURI`) | Optional offchain indexer discovery metadata for circuit-based verifiers; orthogonal to runtime claim verification. |

## 3. Verifiable inference landscape on Ethereum

Real systems bringing ML inference outcomes to Ethereum today split across five verification architectures. None dominate across all model sizes, latencies, and budgets. A credible ERC must accommodate all five without disguising their trust differences.

### 3.1 Empirical system metrics

| System | Proving / verification mechanism | Target model scale | Proof or payload size | Proving / finality latency | EVM verification gas | Trust beyond Ethereum consensus |
|---|---|---|---|---|---|---|
| **EZKL** | Halo2 + BN254 KZG Plonk (`create-evm-verifier`) | Small ONNX MLPs, CNNs, quantized tabular models (10K to ~10M params) | ~1 KB to 3 KB | Seconds to minutes per inference (circuit size dependent) | ~250,000 to 500,000 gas (typically 300k to 450k; verifier bytecode near 24 KB EIP-170 cap) | Halo2 circuit soundness, KZG Powers of Tau setup, BN254 discrete log |
| **FlashProve** (Anthropic, commit `9e2bdd8`) | Specialized sumcheck + BLAKE2b commitment; exact-match policy | Llama 4 Maverick (400B MoE), up to 1,024 tokens on 1x H100 80 GB | **18.78 MB** average (~21 s 1-thread C++ CPU verify, 3.53 GB memory) | ~39 min one-time model commit; ~110 prompt tok/s at batch 24 | **Direct L1 ruled out** (187.8M to 751.2M calldata gas vs 16.77M EIP-7825 tx cap); requires wrapper or async route | FlashProve random-oracle soundness + chosen wrapper or attester trust |
| **Lagrange DeepProve** | Sumcheck + logup GKR polynomial IOPs | CNNs up to GPT-2 and Gemma 3 (512 tokens) | **~10.7 MiB** (GPT-2, 512 tok); **~27 MiB** (Gemma 3, 512 tok) | ~7.6 min (GPT-2) to ~19 min (Gemma 3) on 24-core / 504 GB CPU host; 1.3 to 4.3 s native CPU verify | Native MiB proof ruled out for direct L1 calldata; requires recursive SNARK compression or AVS settlement | Sumcheck/GKR + recursive SNARK soundness (or AVS stake if attested) |
| **Modulus Remainder** | Data-parallel GKR with multi-stage claim aggregation | Decision forests, structured ML layers | Sublinear GKR transcript (wrapped via KZG/SNARK for EVM) | < 54 s for 128 trees (height 9, batch 128 x 64 features; ~180x CPU inference overhead) | ~300,000 to 500,000 gas when KZG/SNARK wrapped | GKR + BN254 KZG soundness |
| **Succinct SP1** (zkVM wrapper) | RISC-V STARK recursively wrapped into BN254 Groth16 or PLONK (`SP1VerifierGateway`) | Arbitrary deterministic RISC-V guest (small ML inference or native verifier replay) | **~260 B** (Groth16) or **~868 B** (PLONK) | Minutes to GPU-hours depending on guest RISC-V cycle count (PLONK wrap costs ~3x to 4x Groth16) | **~270,000 gas** (Groth16); ~300,000 to 400,000+ gas (PLONK) | Guest code equivalence, SP1 STARK-to-SNARK soundness, Aztec Ignition + Succinct setup (Groth16), BN254 |
| **RISC Zero** (zkVM wrapper) | RISC-V STARK recursively wrapped into BN254 Groth16 (`RiscZeroGroth16Verifier`) | Arbitrary deterministic RISC-V guest | **128 B** compressed / **256 B** EVM calldata | Minutes to GPU-hours depending on guest RISC-V cycles | **~250,000 to 350,000 gas** (typically ~257k gas) | Guest code equivalence, RISC Zero soundness, Groth16 trusted setup, BN254 |
| **a16z Jolt** (zkVM) | RISC-V zkVM using Lasso lookup arguments + sumcheck | Deterministic RISC-V programs | Depends on outer PCS / SNARK compression | Fast lookup-based witness proving; SNARK wrapper required for low L1 gas | ~250,000 to 500,000 gas once Groth16/KZG wrapped | Lasso/Jolt soundness + outer PCS setup |
| **Giza** (Orion / LuminAIR + S-two) | ONNX to Cairo / custom Circle STARK AIRs on Starknet | Tabular models, MLPs, small transformers | ~1.5 MB academic Orion baseline ($2^{20}$ gates); STARK proofs verified on L2 | Seconds to minutes offchain; L1 finality waits on Starknet state root settlement (hours) | Verified natively on Starknet; reaches L1 only via amortized rollup validity proof | Cairo/LuminAIR AIR soundness + Starknet L1 rollup verifier |
| **ORA `opML` / OAO** | Optimistic execution + interactive bisection fraud proof ("Pinpoint") | Large models including LLaMA-7B and Stable Diffusion | Output bytes/hash (~32 B to few KB on normal path) | Submission in 1 block, but **finality requires challenge window** (hours to days) | ~50,000 to 150,000 gas on unchallenged path + callback; multi-tx bisection on dispute | **1-of-N honest watcher** online + L1 censorship resistance during challenge window + deterministic VM spec |
| **EigenLayer AVS / Restaked Committees** | Restaked operators sign claim digests (BLS/ECDSA), optionally backed by ZK or slashing rules | Arbitrary models | ~64 B to ~256 B aggregate signature | Seconds to minutes | ~50,000 to 150,000 gas (ECDSA or BN254 BLS check) | Honest stake majority up to slashable collateral; intersubjective or fraud-proof slashing latency |
| **TEE / Attested** (SGX, TDX, SEV-SNP, H100 CC, Ritual Infernet) | Enclave runs model or native proof verifier; signs EIP-712 digest (quote checked at registration or offchain) | Full LLMs and arbitrary verifiers | **65 B** EIP-712 signature per call (~1 KB to 8 KB raw quote on registration) | Milliseconds to seconds (near native inference or 21 s CPU check) | **~30,000 to 60,000 gas** per EIP-712 `ecrecover` (~100k to 500k+ gas if checking P256/RSA quote onchain) | Hardware vendor root of trust (Intel/AMD/NVIDIA/AWS), microcode patching, physical/side-channel resistance, or signer key |

Sources for concrete figures above:

- EZKL: Halo2-KZG Solidity verifier documentation and ONNX benchmark literature (`ezkl create-evm-verifier` on BN254).
- FlashProve: Anthropic `FlashProve` repository at commit `9e2bdd8ff5bf9c62f18263d7dac189b0400b260c`, `guide/performance.md` (Llama 4 Maverick on 1x H100 80 GB) and Ethereum EIP-7623 / EIP-7825 gas bounds calculated in `docs/SPEC.md` section 2.7.
- Lagrange DeepProve: Lagrange Labs `deep-prove` technical benchmarks (single 24-core, 504 GB memory CPU host running GPT-2 and Gemma 3 at 512 tokens).
- Modulus Remainder: Modulus Labs, *Remainder: GKR for Decision Forests* on IACR ePrint (128 trees, height 9, batch 128, 64 features).
- Succinct SP1: Succinct `sp1-contracts` (`SP1VerifierGateway`) documentation (Groth16 ~260 bytes and ~270k gas; PLONK ~868 bytes and 3x to 4x wrapping cost).
- RISC Zero: `risc0-ethereum` (`RiscZeroGroth16Verifier`) documentation and gas benchmarks (128-byte compressed / 256-byte calldata Groth16 seal, ~250k to 350k gas).
- Giza: Giza Orion / LuminAIR documentation on Starknet and Xie et al., *Orion: Zero Knowledge Proof with Linear Prover Time* (CRYPTO / IACR ePrint, $2^{20}$ gates ~1.5 MB proof, 3.09 s prover).
- ORA `opML`: Conway et al., *opML: Optimistic Machine Learning on Blockchain* (arXiv:2401.17555) and ORA Onchain AI Oracle (OAO) documentation.

### 3.2 Five design mandates derived from the landscape

1. Uniform `bytes32` commitments keep the claim agnostic to proving systems. A circuit verifier pins `(vkHash, circuitHash)`, FlashProve pins a 32-byte weight commitment plus three public config files (`policy.txt`, `KL.bin`, `layout.txt`), `opML` pins a quantized model image root in a deterministic VM, and a TEE pins an enclave measurement (`MRENCLAVE` or `PCR0`) plus model SHA-256. Using `bytes32` fields (`modelCommitment`, `inputCommitment`, `outputCommitment`, `policyCommitment`, `context`) fits all of them without circuit-specific structs.
2. `policyCommitment` is required for numerical and decoding determinism. Floating-point matrix multiplication is non-associative across GPU thread schedules. EZKL enforces fixed-point scale factors and lookup tables; FlashProve proves exact-match greedy token selection (`policy = 1`, where soundness holds) and distinguishes it from relaxed policies; `opML` enforces deterministic CPU or WASM floating-point emulation. Without `policyCommitment` in the claim digest, two verifiers can disagree on the same `(model, input, output)` tuple.
3. Synchronous verification needs an asynchronous settlement extension alongside it. Groth16, PLONK, Halo2-KZG, and EIP-712 attestations fit inside a single transaction (`65 B` to `3 KB`, `30k` to `500k` gas). Native LLM proofs (10.7 MiB to 27 MiB in DeepProve, 18.78 MB in FlashProve), Starknet L2-to-L1 state settlements, batch proof aggregators, and multi-hour `opML` challenge windows cannot verify synchronously in one L1 calldata call. A small synchronous `verifyInference` core paired with an optional `IERCXXXXAsyncVerifier` receipt interface covers every viable route.
4. Verifiers must expose a machine-readable assurance route onchain. Because an EIP-712 attestation (`35k` gas), an unchallenged `opML` assertion, a zkVM-wrapped FlashProve proof (`~270k` gas), and a direct Halo2 or Groth16 validity proof all return `true` in naive boolean interfaces, the verifier must return or declare an explicit `VerificationRoute` (`ValidityProof`, `WrappedValidityProof`, `Optimistic`, `TeeAttested`, `SignerAttested`) so consumer contracts can enforce acceptable-route bitmasks onchain.
5. Proof-gated action contracts need explicit liveness and timelock rules. Across every non-TEE route, proving or challenge finality takes minutes to days, and GPU provers can stall or censor unfavorable verdicts. Proof-gated contracts must accept permissionless proof submission, snapshot inputs from contract state at request time, bound proof submission with a grace window, execute a deterministic fallback path when no proof arrives, and timelock changes to model, policy, and verifier configurations.
