module Primitives.IntTokenScenarios (testCases) where

import Prelude hiding ((==), (>), (<=))
import Primitives.IntToken

testCases :: [(String, IO ())]
testCases = [("add-and-split", addAndSplit)]

addAndSplit :: IO ()
addAndSplit = runProof $ do
    left <- newIntToken
    right <- newIntToken
    let total = left + right
    ensure (total == left + right)

    let limit = 5
    let (matched, unmatched) = split (> limit) left
    ensure (matched > limit)
    ensure (unmatched <= limit)
