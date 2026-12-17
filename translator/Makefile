CABAL ?= cabal
CABAL_BUILDDIR ?= build/dist-newstyle
CABAL_ARGS ?= --build-summary="$(abspath ../build/cabal-build-summary.log)" --build-log="$(abspath ../build/cabal-build.log)"
PYTHON ?= python3

TEST_CASES := Schedule File SpinLock AtomicCalls
SELECTED_CASES := $(if $(strip $(CASE)),$(strip $(CASE)),$(TEST_CASES))
SUITE_Schedule := schedule-tests
SUITE_File := file-tests
SUITE_SpinLock := spinlock-tests
SUITE_AtomicCalls := atomic-calls-tests

ifneq ($(filter-out $(TEST_CASES),$(SELECTED_CASES)),)
$(error Unknown translator test case: $(CASE). Run `make -C translator list-tests` for available cases)
endif

.PHONY: test list-tests prepare-Schedule prepare-File prepare-SpinLock prepare-AtomicCalls

test: $(addprefix prepare-,$(SELECTED_CASES))
	cd .. && $(CABAL) $(CABAL_ARGS) test --builddir="$(CABAL_BUILDDIR)" $(foreach name,$(SELECTED_CASES),$(SUITE_$(name))) --test-show-details=direct

prepare-Schedule:
	cd .. && $(PYTHON) translator/translate.py translator/test/schedule build/translator-test/schedule

prepare-File:
	cd .. && $(PYTHON) translator/translate.py fs/file build/translator-test/file

prepare-SpinLock:
	cd .. && $(PYTHON) translator/translate.py translator/test/spinlock build/translator-test/spinlock

prepare-AtomicCalls:
	cd .. && $(PYTHON) translator/translate.py translator/test/atomic-calls build/translator-test/atomic-calls

list-tests:
	@printf '%s\n' $(TEST_CASES)
