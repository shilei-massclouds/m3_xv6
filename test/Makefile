CABAL ?= cabal

.PHONY: all run clean

all:
	$(CABAL) build

run:
	$(CABAL) run int-token-proof

clean:
	$(CABAL) clean
	$(RM) main *.hi *.o
