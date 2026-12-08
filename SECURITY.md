# Security

## Reporting a vulnerability

Report security defects privately through [GitHub private vulnerability reporting](https://github.com/AbdelStark/viag-erc/security/advisories/new). Do not open a public issue or post exploit details on Ethereum Magicians before a fix is agreed.

Maintainers acknowledge reports within three working days and coordinate a disclosure timeline with the reporter, normally within 90 days.

## What counts as a vulnerability

- Any flaw in [ethereum/ERCs#2340](https://github.com/ethereum/ERCs/pull/2340) or [src/VerifiableInference.sol](src/VerifiableInference.sol) that permits cross-chain, cross-contract, cross-action, or malleable-evidence replay of an `InferenceClaim`, scalar-field aliasing (`limb >= r`), or EIP-712 domain collision.
- Any flaw in [src/reference/](src/reference/) where a verifier accepts a forged, tampered, or disputed proof/attestation, returns `valid == true` with `AssuranceClass.Unverified`, or spoofs a stronger `AssuranceClass` than established.
- Any state-machine defect in `ReferenceWithdrawalGate` violating invariants `S1` to `S5`: unreserved vault insolvency, bypass of `allowedAssuranceMask`, premature payout before `unlockAt`, permanent liveness deadlock when offchain provers stall, compression of `minReviewPeriod` on late fallback calls, or mid-flight `configEpoch` swapping.
- Workflow or script defects in `.github/workflows/` or `scripts/` that expose credentials or allow untrusted code execution.

## Scope and audit status

In scope: `main` (`src/`, `test/`, `scripts/`, `.github/workflows/`). Out of scope: vulnerabilities in third-party proving systems, zkVMs, or external EIPs (report those upstream to their maintainers), and statistical false negatives of offchain machine learning models (which cryptographic execution proofs cannot prevent by design).

The contracts in `src/reference/` are un-audited reference implementations illustrating the Draft ERC specification. Do not deploy them to hold production funds without an independent security audit tailored to your verifier backend and governance parameters.
