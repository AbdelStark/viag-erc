# `make check` runs every check CI runs, in the same order.

.PHONY: check fmt fmt-check build test gas gas-check hygiene

check: fmt-check build test gas-check hygiene

fmt:
	forge fmt

fmt-check:
	forge fmt --check

build:
	forge build

test:
	forge test -vv

gas:
	forge snapshot

gas-check:
	forge snapshot --check

hygiene:
	python3 scripts/check_hygiene.py
