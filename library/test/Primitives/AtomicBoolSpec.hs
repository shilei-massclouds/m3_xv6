module Primitives.AtomicBoolSpec (testCases) where

import Prelude hiding ((==), (/=))
import Primitives.AtomicBool
import Primitives.IntToken
import Primitives.ID (newID)
import Verification.Control (Effect(..), current, withCurrent)

testCases :: [(String, IO ())]
testCases =
    [ ("swap returns the old value and store preserves identity", runProof transitions)
    , ("symbolic booleans remain symbolic", runProof symbolicValue)
    , ("swap_until compares the old value and store_notify broadcasts", runProof waitingEffects)
    , ("atomic booleans retain their owning process", runProof ownership)
    ]

transitions :: Proof ()
transitions = do
    original <- newAtomicBool
    independent <- newAtomicBool
    let (locked, previous) = swap original (boolean True)
        (stillLocked, previousAgain) = swap locked (boolean True)
        cleared = store stillLocked (boolean False)
        (lockedAgain, afterStore) = swap cleared (boolean True)
    ensure (previous == boolean False)
    ensure (previousAgain == boolean True)
    ensure (afterStore == boolean False)
    ensure (atomicBoolID lockedAgain == atomicBoolID original)
    ensure (atomicBoolID independent /= atomicBoolID original)

symbolicValue :: Proof ()
symbolicValue = do
    flag <- newAtomicBool
    inputValue <- newIntToken
    let condition = fromPredicate (inputValue == 0)
        (_, observed) = swap (store flag condition) (boolean False)
    ensure (observed == condition)

waitingEffects :: Proof ()
waitingEffects = do
    original <- newAtomicBool
    inputValue <- newIntToken
    let expected = fromPredicate (inputValue == 0)
        (locked, success) = swapUntil original (boolean True) expected current
        (_, failed) = swapUntil locked (boolean True) (boolean False) current
        (cleared, notification) = storeNotify locked (boolean False) current
        (_, observed) = swap cleared (boolean True)
    case success of
        Await condition -> ensure (fromPredicate condition == fromPredicate (inputValue /= 0))
        _ -> error "swap_until should test its completion condition"
    case failed of
        Await condition -> ensure (fromPredicate condition == boolean False)
        _ -> error "swap_until should wait after a failed attempt"
    case notification of
        NotifyAll -> pure ()
        _ -> error "store_notify must broadcast"
    ensure (observed == boolean False)
    ensure (atomicBoolID cleared == atomicBoolID original)

ownership :: Proof ()
ownership = do
    first <- newID
    second <- newID
    original <- newAtomicBool
    let firstContext = withCurrent first
        secondContext = withCurrent second
        (locked, _) = swapUntil original (boolean True) (boolean False) firstContext
        (released, _) = storeNotify locked (boolean False) firstContext
        (taken, _) = swapUntil released (boolean True) (boolean False) secondContext
    ensure (isHeld locked firstContext == boolean True)
    ensure (isHeld locked secondContext == boolean False)
    ensure (isHeld released firstContext == boolean False)
    ensure (isHeld taken secondContext == boolean True)
