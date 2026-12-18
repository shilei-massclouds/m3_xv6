# Library tests

The tests need GHC, `cabal`, and `z3` on `PATH`. Cabal resolves the Haskell
dependencies; Z3 is a separate executable.

From the repository root:

```sh
make run                                   # Translate, build, and run fs/file/__verify__.spec
make test                                  # Run library and translator infrastructure tests
make test-all                              # Run all tests, including object verification
make -C library test                        # Run all library tests
make -C library test CASE=ID                # Run every test for ID
make -C library test CASE=IntToken          # Run every test for IntToken
make -C library test CASE=StringToken       # Run every test for StringToken
make -C library test CASE=AtomicBool        # Check atomic Boolean transitions and identity
make -C library test CASE=Steps             # Check pcs, calls, deferred NEXTHOP and step limits
make -C translator test                     # Run all generated-code tests
make -C translator test CASE=Schedule       # Check process scheduling
make spec-test OBJ=fs/file                  # Check File .spec counterexamples
make -C translator test CASE=SpinLock       # Check a protected counter and bounded spinning
make list-tests                            # List library objects and translator cases
make -C library list-tests                  # List library test objects
make -C translator list-tests               # List translator test cases
```

The root Makefile calls `library/Makefile` and then `translator/Makefile`.
Library tests run through the `library-tests` Cabal suite in `m3-xv6-proof.cabal`.
Select `CASE` at the corresponding module's entry point; the root `make test`
is the entry point for all tests. A library `CASE` selects an object, not an
individual test such as `refinement`. Translator cases prepare their generated
Haskell before running the selected Cabal test suites.

Both module Makefiles invoke Cabal from the repository root and put artifacts
in `build/dist-newstyle/` by default. `CABAL_BUILDDIR` is resolved relative to
that root; `CABAL` and `CABAL_BUILDDIR` can be set at either entry point.
`make clean` removes the configured Cabal build directory and the generated
Haskell under `build/generated/`, `build/translator-test/` and `build/spec-tests/`.

`Primitives/IntTokenSpec.hs` contains focused regression tests.
`Primitives/IntTokenScenarios.hs` contains complete proof scenarios, including
the integer addition and refinement checks. Both run under the `IntToken` object.
`Primitives/StringTokenSpec.hs` tests symbolic lengths, slicing and string
equality. `Primitives/StringTokenScenarios.hs` captures the six assertions from
the original example in the `compose-and-refine` scenario. Both run under the
`StringToken` object.

Run `cabal update` first if Cabal does not have a package index yet.

Import `Primitives.IntToken` for the public API. Inside a proof, use
`value <- newIntToken` for a fresh, fixed but unknown integer, or
`value <- input "value"` to give it a label for counterexamples. For a known
integer, use `let limit = 5 :: IntToken`. Arithmetic builds expressions. The
module's comparison operators return predicates, so hide their Prelude
counterparts when importing them unqualified.

Combine predicates with `.&&.`. To allocate an integer in a half-open range,
use `value <- newIntTokenInRange lower upper`. The constructor records an
obligation that both bounds are available and `lower < upper` before adding
the restriction on the new value. An invalid range therefore cannot silently
discard states that were possible before construction.

`Primitives.ID` exposes the opaque `ID` type and `newID :: Proof ID`.
`newIntToken`, `input`, and `newStringToken` allocate IDs from the same source
as `newID`, unique within one proof run. A composite constructor can use `newID`
for its own identity, separate from the IDs of its members. Use `intTokenID` or
`stringTokenID` to inspect a token's optional allocation ID: aliases and
`refineBy` preserve it, while literals, arithmetic, lengths, concatenations,
and slices do not allocate IDs of their own. Different IDs do not imply
different values. String fragments retain their source IDs through slicing and
concatenation. Use `ensure (leftID /= rightID)` to prove distinct identities.

`refineBy` works on both `IntToken` and `StringToken`. It returns two views of
the same value, carrying the predicate and its negation respectively. For
example, `refineBy (\token -> token.len >= 2) original` returns a view for lengths
of at least two and a view for shorter lengths. The guards follow those views
through later operations without narrowing the original token.

`ensure` records an assertion under its current premises and branch guards.
`checkProof` returns one result per assertion in source order, distinguishing
counterexamples, unreachable branches, inconsistent premises, and inconclusive
checks. Bounded execution can also return `StepLimitReached limit` without
running the unfinished path's postconditions. `WaitingStalled` means unfinished
processes are waiting with no Running process available; it also skips the
postconditions. `runProof` fails unless every assertion is proved.

`Primitives.AtomicBool` allocates an identity with `newAtomicBool`, initially
false. Use `boolean True`/`boolean False` or `fromPredicate` for Boolean values.
`swap flag value` returns `(updatedFlag, previousValue)` and `store flag value`
returns the updated flag. Both preserve `atomicBoolID`. The generated
interpreter commits each operation as one shared access. `asPredicate` converts
a Boolean value to a condition for symbolic branching.

`swapUntil flag value expected current` returns the updated flag and an Await
effect comparing its previous value with `expected`. The interpreter advances
on success, or parks that process at the same pc in BusyCheck on failure.
`storeNotify flag value` returns the updated flag and a NotifyAll effect,
which wakes every BusyCheck process globally. `Verification.Control` supplies
the opaque `current` capability and effect constructors. The spec spellings
are `swap_until(value, expected, current)` and `store_notify(value)`.

`newStringToken` creates a fresh, fixed but unknown string, possibly empty.
`(++)` concatenates its source fragments, `stringLength` returns an `IntToken`,
and `slice start end token` uses half-open bounds. Bounds are clipped to the
string length, negative bounds are clipped to zero, and reversed ranges are
empty. `sliceFrom start token` slices to the end.

Enable `OverloadedRecordDot` to write `token.len` in place of
`stringLength token`. Use `sliceFrom start token` for a `.spec` slice such
as `token[start:]`; the bracket syntax belongs to `.spec`, not to Haskell.

`==` and `/=` on `StringToken` compare the sequence of source IDs and offsets,
not byte values or the way that sequence is split into fragments. All empty
strings are equal. Known empty fragments are dropped, and known contiguous
fragments from the same source are merged; the integer solver checks any
remaining symbolic boundaries. These operators return predicates for `ensure`
and `refineBy`. `sameString` is an alias for `==` on strings.
