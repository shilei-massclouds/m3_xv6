export CABAL ?= cabal
export CABAL_BUILDDIR ?= build/dist-newstyle
export REPLAY REPLAY_FILE MAX_STEPS
PYTHON ?= python3
REPLAY_ARGS = $(if $(strip $(REPLAY)),--replay "$$REPLAY") \
              $(if $(strip $(REPLAY_FILE)),--replay-file "$$REPLAY_FILE") \
              $(if $(strip $(MAX_STEPS)),--max-steps "$$MAX_STEPS")

.PHONY: all build run translate test test-schedule test-file test-spinlock list-tests clean

all: build

build: translate
	$(CABAL) build --builddir="$(CABAL_BUILDDIR)" exe:int-token-proof

run: translate
	$(CABAL) run --builddir="$(CABAL_BUILDDIR)" int-token-proof $(if $(strip $(REPLAY_ARGS)),-- $(REPLAY_ARGS))

translate:
	$(PYTHON) translator/translate.py fs build/generated

test:
ifeq ($(filter Schedule File SpinLock,$(CASE)),)
	$(MAKE) -C library/test test
endif
ifeq ($(filter-out Schedule,$(CASE)),)
	$(MAKE) test-schedule
endif
ifeq ($(filter-out File,$(CASE)),)
	$(MAKE) test-file
endif
ifeq ($(filter-out SpinLock,$(CASE)),)
	$(MAKE) test-spinlock
endif

test-schedule:
	$(PYTHON) translator/translate.py translator/test/schedule build/translator-test/schedule
	$(CABAL) test --builddir="$(CABAL_BUILDDIR)" schedule-tests --test-show-details=direct

test-file: translate
	$(CABAL) test --builddir="$(CABAL_BUILDDIR)" file-tests --test-show-details=direct

test-spinlock:
	$(PYTHON) translator/translate.py translator/test/spinlock build/translator-test/spinlock
	$(CABAL) test --builddir="$(CABAL_BUILDDIR)" spinlock-tests --test-show-details=direct

list-tests:
	$(MAKE) -C library/test list-tests
	@printf '%s\n' Schedule File SpinLock

clean:
	$(CABAL) clean --builddir="$(CABAL_BUILDDIR)"
	$(RM) -r -- build/generated build/translator-test
