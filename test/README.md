# IntToken example and tests

The tests need GHC, `cabal`, and `z3` on `PATH`. Cabal resolves the Haskell
dependencies; Z3 is a separate executable.

From the repository root:

```sh
make run                 # Build and run the example in the root Main.hs
make test                # Run all regression tests
make test CASE=IntToken  # Run every test for IntToken
make list-tests          # List the available test objects
```

The root Makefile delegates testing to `test/Makefile`. You can also invoke it
directly with `make -C test test CASE=IntToken`. `CASE` selects an object, not
an individual test such as `split`.

Run `cabal update` first if Cabal does not have a package index yet.

Import `Primitives.IntToken` for the public API. Each `input` creates a fresh,
fixed but unknown integer; its name is only a label for counterexamples.
Arithmetic builds expressions. The module's comparison operators return
predicates, so hide their Prelude counterparts when importing them unqualified.

`split` returns two views of the same value, carrying the predicate and its
negation respectively. The guards follow those views through later operations
without narrowing the original token. `assume` explicitly adds a predicate
and its guard as premises for subsequent assertions.

`ensure` records an assertion under its current premises and branch guards.
`checkProof` returns one result per assertion in source order, distinguishing
counterexamples, unreachable branches, inconsistent premises, and inconclusive
checks. `runProof` fails unless every assertion is proved.
