export CABAL ?= cabal
export CABAL_BUILDDIR ?= build/dist-newstyle
PYTHON ?= python3

.PHONY: all run translate build-generated run-generated test list-tests clean

all:
	$(CABAL) build --builddir="$(CABAL_BUILDDIR)"

run:
	$(CABAL) run --builddir="$(CABAL_BUILDDIR)" int-token-proof

translate:
	$(PYTHON) translator/translate.py fs build/generated

build-generated: translate
	$(CABAL) build --builddir="$(CABAL_BUILDDIR)" -fgenerated exe:int-token-proof

run-generated: translate
	$(CABAL) run --builddir="$(CABAL_BUILDDIR)" -fgenerated int-token-proof

test list-tests:
	$(MAKE) -C library/test $@

clean:
	$(CABAL) clean --builddir="$(CABAL_BUILDDIR)"
