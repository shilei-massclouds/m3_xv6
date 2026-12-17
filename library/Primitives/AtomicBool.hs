module Primitives.AtomicBool
    ( AtomicBool, BoolToken, boolean, fromPredicate, asPredicate
    , newAtomicBool, atomicBoolID, swap, store, swapUntil, storeNotify, isHeld
    ) where

import Prelude hiding ((==), (/=))
import qualified Prelude
import qualified Data.SBV as SBV
import Primitives.ID (ID, newID)
import Primitives.IntToken.Internal (Predicate(..), Proof, TokenEquality(..))
import Verification.Control (Current, Effect(..), await, currentID)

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

data AtomicBool = AtomicBool ID BoolToken [(SBV.SBool, Maybe ID)]

newAtomicBool :: Proof AtomicBool
newAtomicBool = do
    identity <- newID
    pure (AtomicBool identity (boolean False) [(SBV.literal True, Nothing)])

atomicBoolID :: AtomicBool -> ID
atomicBoolID (AtomicBool identity _ _) = identity

condition :: Predicate -> SBV.SBool
condition (Predicate value guard) = guard SBV..&& value

withOwner :: SBV.SBool -> Maybe ID -> [(SBV.SBool, Maybe ID)] -> [(SBV.SBool, Maybe ID)]
withOwner predicate owner cases = concatMap split cases
  where
    split (guard, previous) =
        [ (guard SBV..&& predicate, owner)
        , (guard SBV..&& SBV.sNot predicate, previous)
        ]

ownerPredicate :: AtomicBool -> Current -> Predicate
ownerPredicate (AtomicBool _ _ cases) context =
    Predicate (SBV.sOr [guard | (guard, Just identity) <- cases,
                                identity Prelude.== currentID context])
              (SBV.literal True)

-- The interpreter commits this state transition as one shared access.
swap :: AtomicBool -> BoolToken -> (AtomicBool, BoolToken)
swap (AtomicBool identity previous cases) value = (AtomicBool identity value cases, previous)

store :: AtomicBool -> BoolToken -> AtomicBool
store (AtomicBool identity _ cases) value = AtomicBool identity value cases

-- A failed attempt still commits its swap, then parks the current instruction.
swapUntil :: AtomicBool -> BoolToken -> BoolToken -> Current -> (AtomicBool, Effect)
swapUntil flag value expected context =
    let (updated, previous) = swap flag value
        successful = condition (previous == expected)
        AtomicBool identity currentValue cases = updated
    in (AtomicBool identity currentValue (withOwner successful (Just (currentID context)) cases),
        await context (previous == expected))

storeNotify :: AtomicBool -> BoolToken -> Current -> (AtomicBool, Effect)
storeNotify flag value context =
    let AtomicBool identity currentValue cases = store flag value
        released = condition (ownerPredicate flag context)
    in (AtomicBool identity currentValue (withOwner released Nothing cases), NotifyAll)

isHeld :: AtomicBool -> Current -> BoolToken
isHeld flag context = fromPredicate (ownerPredicate flag context)
