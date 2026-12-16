CABAL ?= cabal
CABAL_BUILDDIR ?= build/dist-newstyle
PYTHON ?= python3

TEST_CASES := Schedule File SpinLock
SELECTED_CASES := $(if $(strip $(CASE)),$(strip $(CASE)),$(TEST_CASES))
SUITE_Schedule := schedule-tests
SUITE_File := file-tests
SUITE_SpinLock := spinlock-tests

ifneq ($(filter-out $(TEST_CASES),$(SELECTED_CASES)),)
$(error Unknown translator test case: $(CASE). Run `make -C translator list-tests` for available cases)
endif

.PHONY: test list-tests prepare-Schedule prepare-File prepare-SpinLock

test: $(addprefix prepare-,$(SELECTED_CASES))
	cd .. && $(CABAL) test --builddir="$(CABAL_BUILDDIR)" $(foreach name,$(SELECTED_CASES),$(SUITE_$(name))) --test-show-details=direct

prepare-Schedule:
	cd .. && $(PYTHON) translator/translate.py translator/test/schedule build/translator-test/schedule

prepare-File:
	cd .. && $(PYTHON) translator/translate.py fs build/generated

prepare-SpinLock:
	cd .. && $(PYTHON) translator/translate.py translator/test/spinlock build/translator-test/spinlock

list-tests:
	@printf '%s\n' $(TEST_CASES)
