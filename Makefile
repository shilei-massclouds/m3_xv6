export CABAL ?= cabal

.PHONY: all run test list-tests clean

all:
	$(CABAL) build

run:
	$(CABAL) run int-token-proof

test list-tests:
	$(MAKE) -C test $@

clean:
	$(CABAL) clean
