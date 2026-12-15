export CABAL ?= cabal
export CABAL_BUILDDIR ?= build/dist-newstyle
export REPLAY
PYTHON ?= python3

.PHONY: all build run translate test test-schedule test-file list-tests clean

all: build

build: translate
	$(CABAL) build --builddir="$(CABAL_BUILDDIR)" exe:int-token-proof

run: translate
	$(CABAL) run --builddir="$(CABAL_BUILDDIR)" int-token-proof $(if $(strip $(REPLAY)),-- --replay "$$REPLAY")

translate:
	$(PYTHON) translator/translate.py fs build/generated

test:
ifeq ($(filter Schedule File,$(CASE)),)
	$(MAKE) -C library/test test
endif
ifeq ($(filter-out Schedule,$(CASE)),)
	$(MAKE) test-schedule
endif
ifeq ($(filter-out File,$(CASE)),)
	$(MAKE) test-file
endif

test-schedule:
	$(PYTHON) translator/translate.py translator/test/schedule build/translator-test/schedule
	$(CABAL) test --builddir="$(CABAL_BUILDDIR)" schedule-tests --test-show-details=direct

test-file: translate
	$(CABAL) test --builddir="$(CABAL_BUILDDIR)" file-tests --test-show-details=direct

list-tests:
	$(MAKE) -C library/test list-tests
	@printf '%s\n' Schedule File

clean:
	$(CABAL) clean --builddir="$(CABAL_BUILDDIR)"
	$(RM) -r -- build/generated build/translator-test
