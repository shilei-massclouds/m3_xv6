CABAL ?= cabal
CABAL_BUILDDIR ?= build/dist-newstyle
CABAL_ARGS ?= --build-summary="$(abspath ../build/cabal-build-summary.log)" --build-log="$(abspath ../build/cabal-build.log)"
PYTHON ?= python3
OBJ ?= fs/file
MAX_STEPS ?= 64

TEST_CASES := Schedule SpinLock AtomicCalls References ModelLocal ValueObject RefMethod
DEFAULT_CASES := Schedule SpinLock AtomicCalls References ModelLocal ValueObject RefMethod
SELECTED_CASES := $(if $(strip $(CASE)),$(strip $(CASE)),$(DEFAULT_CASES))
SUITE_Schedule := schedule-tests
SUITE_SpinLock := spinlock-tests
SUITE_AtomicCalls := atomic-calls-tests
SUITE_References := references-tests
SUITE_ModelLocal := model-local-tests
SUITE_ValueObject := value-object-tests
SUITE_RefMethod := ref-method-tests

ifneq ($(filter-out $(TEST_CASES),$(SELECTED_CASES)),)
$(error Unknown translator test case: $(CASE). Run `make -C translator list-tests` for available cases)
endif

.PHONY: test error-tests spec-test list-tests prepare-Schedule prepare-SpinLock prepare-AtomicCalls prepare-References prepare-ModelLocal prepare-ValueObject prepare-RefMethod

test: error-tests $(addprefix prepare-,$(SELECTED_CASES))
	cd .. && $(CABAL) $(CABAL_ARGS) test --builddir="$(CABAL_BUILDDIR)" $(foreach name,$(SELECTED_CASES),$(SUITE_$(name))) --test-show-details=direct

error-tests:
	cd .. && $(PYTHON) translator/test_translate_errors.py

prepare-Schedule:
	cd .. && $(PYTHON) translator/translate.py translator/test/schedule build/translator-test/schedule

prepare-SpinLock:
	cd .. && $(PYTHON) translator/translate.py translator/test/spinlock build/translator-test/spinlock

prepare-AtomicCalls:
	cd .. && $(PYTHON) translator/translate.py translator/test/atomic-calls build/translator-test/atomic-calls

prepare-References:
	cd .. && $(PYTHON) translator/translate.py translator/test/references build/translator-test/references

prepare-ModelLocal:
	cd .. && $(PYTHON) translator/translate.py translator/test/model-local build/translator-test/model-local

prepare-ValueObject:
	cd .. && $(PYTHON) translator/translate.py translator/test/value-object build/translator-test/value-object

prepare-RefMethod:
	cd .. && $(PYTHON) translator/translate.py translator/test/ref-method build/translator-test/ref-method

spec-test:
	cd .. && $(PYTHON) translator/run_spec_tests.py "$(OBJ)" --max-steps "$(MAX_STEPS)"

list-tests:
	@printf '%s\n' $(TEST_CASES)
