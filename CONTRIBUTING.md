# Contributing

Contributions that sharpen the specification, uncover edge cases in verifier adapters or action gates, or add negative-control tests are welcome.

## Setup

Requires [Foundry](https://getfoundry.sh/) (`forge` 1.0+) and Python 3.10+. The repository uses zero git submodules and runs offline after clone:

```sh
git clone https://github.com/AbdelStark/viag-erc.git
cd viag-erc
make check
```

## Before opening a pull request

- `make check` passes (`forge fmt --check`, `forge build`, `forge test -vv`, `forge snapshot --check`, and `python3 scripts/check_hygiene.py`).
- Both `forge build --use 0.8.20` and `forge build --use 0.8.28` succeed without errors.
- Every new binding or state rule ships with a negative-control test in [test/VerifiableInference.t.sol](test/VerifiableInference.t.sol) that fails without the check. If gas changes intentionally, run `make gas` and commit the updated `.gas-snapshot`.
- Edits to [erc/erc-draft.md](erc/erc-draft.md) obey `ethereum/ERCs` `eipw` rules: exact preamble order, 8 mandatory H2 sections, `./eip-<N>.md` links on first mention only, no backticked `EIP-N` or `ERC-N` spans, and no external URLs outside `rfc-editor.org` (put external benchmarks and repository links in [erc/companion-notes.md](erc/companion-notes.md)).
- Prose uses plain active-voice sentences with zero em dashes or en dashes, and every number states its unit, formula, conditions, and source. See [AGENTS.md](AGENTS.md) for the full house rules.

## Commits and licensing

All contributions to this repository are released under [CC0 1.0 Universal](LICENSE.md), matching the upstream copyright waiver required by `ethereum/ERCs`. Write imperative commit subjects under 72 characters explaining what changed and why.

## Security issues and conduct

Do not file public issues for verification bypasses or solvency bugs; follow [SECURITY.md](SECURITY.md). Participation follows the [Contributor Covenant](CODE_OF_CONDUCT.md).
