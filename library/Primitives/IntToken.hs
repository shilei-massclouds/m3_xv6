module Primitives.IntToken
    ( IntToken
    , Predicate
    , Proof
    , ProofResult(..)
    , newIntToken
    , newIntTokenAtLeast
    , newIntTokenInRange
    , intTokenID
    , falseIntToken
    , input
    , assume
    , negatePredicate
    , TokenRefinement(refineBy)
    , Assertion(ensure)
    , checkProof
    , runProof
    , TokenEquality((==), (/=))
    , (<), (<=), (>), (>=)
    , (.&&.), (.||.)
    ) where

import Prelude hiding ((==), (/=), (<), (<=), (>), (>=))
import Primitives.IntToken.Internal
