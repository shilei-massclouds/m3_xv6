export CABAL ?= cabal
export CABAL_BUILDDIR ?= build/dist-newstyle

.PHONY: all run test list-tests clean

all:
	$(CABAL) build --builddir="$(CABAL_BUILDDIR)"

run:
	$(CABAL) run --builddir="$(CABAL_BUILDDIR)" int-token-proof

test list-tests:
	$(MAKE) -C library/test $@

clean:
	$(CABAL) clean --builddir="$(CABAL_BUILDDIR)"
