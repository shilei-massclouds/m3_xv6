module Primitives.AtomicBool
    ( AtomicBool, BoolToken, boolean, fromPredicate, asPredicate
    , newAtomicBool, atomicBoolID, swap, store, swapUntil, storeNotify
    ) where

import Prelude hiding ((==), (/=))
import qualified Data.SBV as SBV
import Primitives.ID (ID, newID)
import Primitives.IntToken.Internal (Predicate(..), Proof, TokenEquality(..))
import Verification.Control (Current, Effect(..), await)

newtype BoolToken = BoolToken Predicate

boolean :: Bool -> BoolToken
boolean value = BoolToken (Predicate (SBV.literal value) (SBV.literal True))

fromPredicate :: Predicate -> BoolToken
fromPredicate = BoolToken

asPredicate :: BoolToken -> Predicate
asPredicate (BoolToken predicate) = predicate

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
store (AtomicBool identity _) = AtomicBool identity

-- A failed attempt still commits its swap, then parks the current instruction.
swapUntil :: AtomicBool -> BoolToken -> BoolToken -> Current -> (AtomicBool, Effect)
swapUntil flag value expected context =
    let (updated, previous) = swap flag value
    in (updated, await context (previous == expected))

storeNotify :: AtomicBool -> BoolToken -> (AtomicBool, Effect)
storeNotify flag value = (store flag value, NotifyAll)
