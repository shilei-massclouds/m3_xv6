CABAL ?= cabal
CABAL_BUILDDIR ?= build/dist-newstyle

export CASE

.PHONY: test list-tests

test:
	cd .. && $(CABAL) test --builddir="$(CABAL_BUILDDIR)" int-token-tests --test-show-details=direct $(if $(strip $(CASE)),--test-option=--object --test-option="$$CASE")

list-tests:
	cd .. && $(CABAL) test --builddir="$(CABAL_BUILDDIR)" int-token-tests --test-show-details=direct --test-option=--list
