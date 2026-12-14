module Primitives.IntToken
    ( IntToken
    , Predicate
    , Proof
    , ProofResult(..)
    , newIntToken
    , input
    , assume
    , split
    , ensure
    , checkProof
    , runProof
    , (==), (/=), (<), (<=), (>), (>=)
    ) where

import Prelude hiding ((==), (/=), (<), (<=), (>), (>=))
import Primitives.IntToken.Internal
