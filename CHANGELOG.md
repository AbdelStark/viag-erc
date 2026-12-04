# Changelog

## 0.1.0 (2026-12-04)

- Added initial Draft ERC specification (`erc/erc-draft.md`), Fellowship of Ethereum Magicians thread starter (`erc/ethereum-magicians-post.md`), and co-author brief (`erc/companion-notes.md`).
- Added standalone Solidity `^0.8.20` normative types, `InferenceClaims` library, and ERC-165 interfaces (`src/VerifiableInference.sol`).
- Added modular reference contracts (`ZkVmWrappedVerifier`, `Eip712SignerVerifier`, `AsyncSettlementVerifier`, `ReferenceWithdrawalGate`) under `src/reference/`.
- Added zero-submodule Foundry unit, negative-control, fuzz, and stateful invariant (`S1` to `S5`) test suites under `test/`.
- Added EVM proof-size, calldata, blob, and scalar-field derivations (`docs/research-systems.md`) and ERC/zkML ecosystem analysis (`docs/research-landscape.md`).
