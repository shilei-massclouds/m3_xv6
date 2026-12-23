export CABAL ?= cabal
export CABAL_BUILDDIR ?= build/dist-newstyle
export CABAL_CONFIG ?= build/cabal.config
export CABAL_ARGS ?= --config-file="$(abspath $(CABAL_CONFIG))" --build-summary="$(abspath build/cabal-build-summary.log)" --build-log="$(abspath build/cabal-build.log)"
PYTHON ?= python3
JOBS ?= 4
MAX_STEPS ?= 64
export REPLAY REPLAY_FILE MAX_STEPS
OBJ ?= drivers/block
OBJ_KEY := $(patsubst $(CURDIR)/%,%,$(abspath $(OBJ)))
OBJ_OUTPUT := $(if $(filter /%,$(OBJ_KEY)),external$(OBJ_KEY),$(OBJ_KEY))
GENERATED_DIR := build/generated/$(OBJ_OUTPUT)
OBJ_CABAL_ARGS = --project-file="$(GENERATED_DIR)/cabal.project" --builddir="$(abspath $(CABAL_BUILDDIR))/obj/$(OBJ_OUTPUT)"
REPLAY_ARGS = $(if $(strip $(REPLAY)),--replay "$$REPLAY") \
              $(if $(strip $(REPLAY_FILE)),--replay-file "$$REPLAY_FILE") \
              $(if $(strip $(MAX_STEPS)),--max-steps "$$MAX_STEPS")
SPEC_OBJECTS := $(sort $(patsubst %/__verify__.spec,%,$(wildcard */*/__verify__.spec)))

.PHONY: all build run translate test test-all spec-test list-tests clean

$(CABAL_CONFIG):
	@mkdir -p "$(@D)"
	@printf '%s\n' \
		'repository hackage.haskell.org' \
		'  url: https://hackage-content.haskell.org/' \
		'remote-repo-cache: $(HOME)/.cache/cabal/packages' \
		'build-summary: $(abspath build/cabal-build-summary.log)' > "$@"

all: build

build: $(CABAL_CONFIG) translate
	$(CABAL) $(CABAL_ARGS) build $(OBJ_CABAL_ARGS) exe:m3-xv6-proof

ifneq ($(strip $(REPLAY)$(REPLAY_FILE)),)
run: $(CABAL_CONFIG) translate
	$(CABAL) $(CABAL_ARGS) run $(OBJ_CABAL_ARGS) exe:m3-xv6-proof $(if $(strip $(REPLAY_ARGS)),-- $(REPLAY_ARGS))
else
run: build
	@executable="$$($(CABAL) $(CABAL_ARGS) list-bin $(OBJ_CABAL_ARGS) exe:m3-xv6-proof)"; \
	$(PYTHON) translator/map_reduce.py --executable "$$executable" --jobs "$(JOBS)" \
		--work-dir "build/map-reduce/$(OBJ_OUTPUT)" $(if $(strip $(MAX_STEPS)),--max-steps "$(MAX_STEPS)")
endif

translate:
	$(PYTHON) translator/translate.py "$(OBJ)" "$(GENERATED_DIR)" --executable-package

test: $(CABAL_CONFIG)
	$(MAKE) -C library test
	$(MAKE) -C translator test

test-all: test
	@set -e; for object in $(SPEC_OBJECTS); do \
		$(MAKE) run OBJ="$$object" MAX_STEPS="$(MAX_STEPS)"; \
		$(MAKE) spec-test OBJ="$$object" MAX_STEPS="$(MAX_STEPS)"; \
	done

spec-test: $(CABAL_CONFIG)
	$(MAKE) -C translator spec-test OBJ="$(OBJ)" MAX_STEPS="$(MAX_STEPS)"

list-tests:
	$(MAKE) -C library list-tests
	$(MAKE) -C translator list-tests

clean:
	$(CABAL) clean --builddir="$(CABAL_BUILDDIR)"
	$(RM) -r -- build/generated build/translator-test build/spec-tests build/map-reduce build/cabal.config build/cabal-build.log build/cabal-build-summary.log
