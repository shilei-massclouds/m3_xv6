export CABAL ?= cabal
export CABAL_BUILDDIR ?= build/dist-newstyle
PYTHON ?= python3

.PHONY: all build run translate test test-schedule list-tests clean

all: build

build: translate
	$(CABAL) build --builddir="$(CABAL_BUILDDIR)" exe:int-token-proof

run: translate
	$(CABAL) run --builddir="$(CABAL_BUILDDIR)" int-token-proof

translate:
	$(PYTHON) translator/translate.py fs build/generated

test:
ifneq ($(CASE),Schedule)
	$(MAKE) -C library/test test
endif
ifeq ($(filter-out Schedule,$(CASE)),)
	$(MAKE) test-schedule
endif

test-schedule:
	$(PYTHON) translator/translate.py translator/test/schedule build/translator-test/schedule
	$(CABAL) test --builddir="$(CABAL_BUILDDIR)" schedule-tests --test-show-details=direct

list-tests:
	$(MAKE) -C library/test list-tests
	@printf '%s\n' Schedule

clean:
	$(CABAL) clean --builddir="$(CABAL_BUILDDIR)"
	$(RM) -r -- build/generated build/translator-test
