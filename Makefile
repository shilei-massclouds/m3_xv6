export CABAL ?= cabal
export CABAL_BUILDDIR ?= build/dist-newstyle
export REPLAY REPLAY_FILE MAX_STEPS
PYTHON ?= python3
REPLAY_ARGS = $(if $(strip $(REPLAY)),--replay "$$REPLAY") \
              $(if $(strip $(REPLAY_FILE)),--replay-file "$$REPLAY_FILE") \
              $(if $(strip $(MAX_STEPS)),--max-steps "$$MAX_STEPS")

.PHONY: all build run translate test list-tests clean

all: build

build: translate
	$(CABAL) build --builddir="$(CABAL_BUILDDIR)" exe:int-token-proof

run: translate
	$(CABAL) run --builddir="$(CABAL_BUILDDIR)" int-token-proof $(if $(strip $(REPLAY_ARGS)),-- $(REPLAY_ARGS))

translate:
	$(PYTHON) translator/translate.py fs build/generated

test:
	$(MAKE) -C library test
	$(MAKE) -C translator test

list-tests:
	$(MAKE) -C library list-tests
	$(MAKE) -C translator list-tests

clean:
	$(CABAL) clean --builddir="$(CABAL_BUILDDIR)"
	$(RM) -r -- build/generated build/translator-test
