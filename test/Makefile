GHC ?= ghc
GHCFLAGS ?=

.PHONY: all run clean

all: main

main: Main.hs IntToken.hs
	$(GHC) $(GHCFLAGS) --make $< -o $@

run: main
	@./$<

clean:
	$(RM) main *.hi *.o
