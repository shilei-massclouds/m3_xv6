module Primitives.IntTokenSpec (testCases) where

import Prelude hiding ((==), (/=), (<), (<=), (>), (>=))
import qualified Prelude
import Primitives.IntToken

testCases :: [(String, IO ())]
testCases =
    [ proofCase "arithmetic-identities" (replicate 3 Proved) $ do
        left <- input "left"
        right <- input "right"
        ensure (left == left)
        ensure (left - left == 0)
        ensure (left + right == right + left)

    , proofCase "fresh-tokens" [Proved] $ do
        left <- newIntToken
        right <- newIntToken
        assume (left == 1)
        assume (right == 2)
        ensure (left /= right)

    , proofCase "distinct-inputs" [Proved] $ do
        left <- input "count"
        right <- input "count"
        assume (left == 1)
        assume (right == 2)
        ensure (left + right == 3)

    , proofCase "lower-bounds" [Proved] $ do
        left <- input "left"
        right <- input "right"
        assume (left > 1)
        assume (right > 2)
        ensure (left + right >= 5)

    , proofCase "half-open-ranges" [Proved] $ do
        left <- input "left"
        right <- input "right"
        assume (left > 1)
        assume (left <= 2)
        assume (right > 2)
        assume (right <= 3)
        ensure (left + right == 5)

    , proofCase "fresh-half-open-range" (replicate 6 Proved) $ do
        single <- newIntTokenInRange 2 3
        ensure (single == 2)
        lower <- input "lower"
        value <- newIntTokenInRange lower (lower + 2)
        ensure (value >= lower .&&. value < lower + 2)
        let (atLower, aboveLower) = refineBy (== lower) value
        ensure (atLower == lower)
        ensure (aboveLower == lower + 1)

    , proofCase "range-cannot-hide-an-invalid-bound" [Refuted [("upper", 0)], Proved] $ do
        upper <- input "upper"
        assume (upper >= 0)
        _ <- newIntTokenInRange 0 upper
        ensure (upper > 0)

    , proofCase "range-rejects-a-bound-unavailable-in-some-states" [Refuted [("bound", -1)]] $ do
        bound <- input "bound"
        assume (bound >= -1)
        let (nonnegative, _) = refineBy (>= 0) bound
        _ <- newIntTokenInRange nonnegative (nonnegative + 1)
        pure ()

    , proofCase "predicate-conjunction-retains-guards" [Unreachable] $ do
        initial <- newIntToken
        let (positive, rest) = refineBy (> 0) initial
        ensure (positive > 0 .&&. rest <= 0)

    , proofCase "remaining-count" [Proved, Proved] $ do
        initial <- input "initial"
        used <- input "used"
        assume (initial >= 0)
        assume (used >= 0)
        assume (used <= initial)
        ensure (consume initial used + used == initial)
        ensure (consume initial used >= 0)

    , ("counterexample", checkCounterexample)

    , proofCase "inconsistent-premises" [InconsistentAssumptions] $ do
        initial <- input "initial"
        assume (initial == 0)
        assume (initial > 0)
        ensure (initial == 0)

    , proofCase "refinement" (replicate 5 Proved ++ [Refuted [("initial", 5)]]) $ do
        initial <- input "initial"
        assume (initial >= 5)
        let (above, rest) = refineBy (> 5) initial
        ensure (above > 5)
        ensure (rest <= 5)
        ensure (above == initial)
        ensure (rest == initial)
        ensure (above + 1 >= 7)
        ensure (initial > 5)

    , proofCase "nested-refinement" [Unreachable, Proved] $ do
        initial <- input "initial"
        let (above, _) = refineBy (> 5) initial
            (below, rest) = refineBy (< 3) above
        ensure (below == below)
        ensure (rest > 5)

    , proofCase "disjoint-branches" [Unreachable] $ do
        initial <- input "initial"
        let (above, rest) = refineBy (> 5) initial
        ensure (above + rest == initial + initial)

    , proofCase "assumption-order" [Refuted [("initial", 0)], Proved] $ do
        initial <- input "initial"
        assume (initial >= 0)
        ensure (initial > 0)
        assume (initial > 0)
        ensure (initial > 0)
    ]

checkCounterexample :: IO ()
checkCounterexample = do
    results <- checkProof $ do
        initial <- input "initial"
        used <- input "used"
        assume (initial >= 0)
        assume (used >= 0)
        ensure (consume initial used >= 0)
    case results of
        [Refuted [("initial", initial), ("used", used)]]
            | initial Prelude.>= 0 && used Prelude.> initial -> pure ()
        _ -> fail ("expected a counterexample to nonnegative remaining count, got " ++ show results)

proofCase :: String -> [ProofResult] -> Proof () -> (String, IO ())
proofCase name expected program = (,) name $ do
    actual <- checkProof program
    if actual Prelude.== expected
        then pure ()
        else fail (name ++ ": expected " ++ show expected ++ ", got " ++ show actual)

consume :: IntToken -> IntToken -> IntToken
consume initial used = initial - used
