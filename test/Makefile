CABAL ?= cabal

export CASE

.PHONY: test list-tests

test:
	cd .. && $(CABAL) test --test-show-details=direct $(if $(CASE),--test-option=--object --test-option="$$CASE")

list-tests:
	cd .. && $(CABAL) test int-token-tests --test-show-details=direct --test-option=--list
