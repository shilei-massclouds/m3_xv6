module Primitives.AtomicBoolSpec (testCases) where

import Prelude hiding ((==), (/=))
import Primitives.AtomicBool
import Primitives.IntToken

testCases :: [(String, IO ())]
testCases =
    [ ("swap returns the old value and store preserves identity", runProof transitions)
    , ("symbolic booleans remain symbolic", runProof symbolicValue)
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
