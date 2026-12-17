CABAL ?= cabal
CABAL_BUILDDIR ?= build/dist-newstyle
CABAL_ARGS ?= --build-summary="$(abspath ../build/cabal-build-summary.log)" --build-log="$(abspath ../build/cabal-build.log)"

export CASE

.PHONY: test list-tests

test:
	cd .. && $(CABAL) $(CABAL_ARGS) test --builddir="$(CABAL_BUILDDIR)" library-tests --test-show-details=direct $(if $(strip $(CASE)),--test-option=--object --test-option="$$CASE")

list-tests:
	cd .. && $(CABAL) test --builddir="$(CABAL_BUILDDIR)" library-tests --test-show-details=direct --test-option=--list
