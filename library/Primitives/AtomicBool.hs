module Primitives.AtomicBool
    ( AtomicBool, BoolToken, boolean, fromPredicate, asPredicate, selectBool
    , newAtomicBool, atomicBoolID, swap, store
    ) where

import Prelude hiding ((==), (/=))
import qualified Data.SBV as SBV
import Primitives.ID (ID, newID)
import Primitives.IntToken.Internal (Predicate(..), Proof, TokenEquality(..))

newtype BoolToken = BoolToken Predicate

boolean :: Bool -> BoolToken
boolean value = BoolToken (Predicate (SBV.literal value) (SBV.literal True))

fromPredicate :: Predicate -> BoolToken
fromPredicate = BoolToken

asPredicate :: BoolToken -> Predicate
asPredicate (BoolToken predicate) = predicate

selectBool :: Predicate -> BoolToken -> BoolToken -> BoolToken
selectBool (Predicate condition conditionGuard)
           (BoolToken (Predicate left leftGuard))
           (BoolToken (Predicate right rightGuard)) =
    BoolToken (Predicate (SBV.ite condition left right)
        (conditionGuard SBV..&& (condition SBV..=> leftGuard) SBV..&& (SBV.sNot condition SBV..=> rightGuard)))

instance TokenEquality BoolToken where
    BoolToken (Predicate left leftGuard) == BoolToken (Predicate right rightGuard) =
        Predicate (left SBV..== right) (leftGuard SBV..&& rightGuard)

data AtomicBool = AtomicBool ID BoolToken

newAtomicBool :: Proof AtomicBool
newAtomicBool = do
    identity <- newID
    pure (AtomicBool identity (boolean False))

atomicBoolID :: AtomicBool -> ID
atomicBoolID (AtomicBool identity _) = identity

-- The interpreter commits this state transition as one shared access.
swap :: AtomicBool -> BoolToken -> (AtomicBool, BoolToken)
swap (AtomicBool identity previous) value = (AtomicBool identity value, previous)

store :: AtomicBool -> BoolToken -> AtomicBool
store (AtomicBool identity _) value = AtomicBool identity value
