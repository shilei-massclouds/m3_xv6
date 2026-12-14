module Primitives.IntToken
    ( IntToken
    , Predicate
    , Proof
    , ProofResult(..)
    , newIntToken
    , input
    , assume
    , TokenSplit(split)
    , Assertion(ensure)
    , checkProof
    , runProof
    , TokenEquality((==), (/=))
    , (<), (<=), (>), (>=)
    ) where

import Prelude hiding ((==), (/=), (<), (<=), (>), (>=))
import Primitives.IntToken.Internal
