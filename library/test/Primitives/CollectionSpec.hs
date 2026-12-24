{-# LANGUAGE OverloadedRecordDot #-}

module Primitives.CollectionSpec (testCases) where

import Prelude hiding ((==), (/=), (<), (<=), (>), (>=))
import Primitives.AtomicBool
import Primitives.Collection
import Primitives.IntToken
import Primitives.StringToken

testCases :: [(String, IO ())]
testCases =
    [ ("select-by-index", runProof $ do
        ensure (selectAt 0 [10, 20, 30 :: IntToken] == 10)
        ensure (selectAt 1 [10, 20, 30 :: IntToken] == 20)
        ensure (selectAt 2 [10, 20, 30 :: IntToken] == 30)
        index <- input "index"
        assume (index == 1)
        ensure (selectAt index [10, 20, 30 :: IntToken] == 20))

    , ("update-by-index", runProof $ do
        let values = [1, 2, 3 :: IntToken]
            updated = updateFieldAt 1 id (\value _ -> value) (9 :: IntToken) values
        ensure (selectAt 0 updated == 1)
        ensure (selectAt 1 updated == 9)
        ensure (selectAt 2 updated == 3)
        index <- input "index"
        assume (index == 2)
        let changed = updateFieldAt index id (\value _ -> value) (7 :: IntToken) values
        ensure (selectAt 0 changed == 1)
        ensure (selectAt 2 changed == 7))

    , ("find-first-matching-index", runProof $ do
        let (found, index) = findIndex (\value -> fromPredicate (value == (20 :: IntToken))) [10, 20, 30]
        ensure (found == boolean True)
        ensure (index == 1)
        let (missing, missingIndex) = findIndex (\value -> fromPredicate (value == (99 :: IntToken))) [10, 20, 30]
        ensure (missing == boolean False)
        ensure (missingIndex == 0)
        let (firstFound, firstIndex) = findIndex (\value -> fromPredicate (value == (5 :: IntToken))) [5, 5, 5]
        ensure ((firstFound == boolean True) .&&. (firstIndex == 0))
        left <- input "left"
        middle <- input "middle"
        right <- input "right"
        assume (left /= 7)
        assume (middle == 7)
        assume (right == 7)
        let (symbolicFound, symbolicIndex) = findIndex (\value -> fromPredicate (value == 7)) [left, middle, right]
        ensure ((symbolicFound == boolean True) .&&. (symbolicIndex == 1)))

    , ("select-bool-and-string", runProof $ do
        index <- input "index"
        assume (index == 1)
        let chosenFlag = selectAt index [boolean False, boolean True]
        ensure (chosenFlag == boolean True)
        left <- newStringToken
        right <- newStringToken
        assume (left.len == 1)
        assume (right.len == 2)
        choice <- input "choice"
        assume (choice == 0 .||. choice == 1)
        let chosen = selectAt choice [left, right]
        ensure ((chosen == left) .||. (chosen == right))
        ensure (chosen.len == selectAt choice [left.len, right.len])
        let replaced = updateFieldAt 0 id (\value _ -> value) right [left, left]
        ensure (selectAt 0 replaced == right)
        ensure (selectAt 1 replaced == left))
    ]
