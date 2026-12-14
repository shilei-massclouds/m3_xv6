module Primitives.IntTokenScenarios (testCases) where

import Prelude hiding ((==), (>), (<=))
import Primitives.IntToken

testCases :: [(String, IO ())]
testCases = [("add-and-refine", addAndRefine)]

addAndRefine :: IO ()
addAndRefine = runProof $ do
    left <- newIntToken
    right <- newIntToken
    let total = left + right
    ensure (total == left + right)

    let limit = 5
    let (matched, unmatched) = refineBy (> limit) left
    ensure (matched > limit)
    ensure (unmatched <= limit)
