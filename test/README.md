# IntToken proof tests

The tests need GHC, `cabal`, and `z3` on `PATH`. Cabal resolves the Haskell
dependencies; Z3 is a separate executable.

From the repository root:

```sh
cabal update
make -C test run
```

Use `input` for a symbolic integer and reuse that token wherever the same value
is meant. `assume` adds premises to the current proof. `assertProved` checks that
the conclusion holds for every assignment satisfying those premises.
