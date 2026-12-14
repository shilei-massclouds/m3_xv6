module Primitives.StringTokenSpec (testCases) where

import Prelude hiding ((++), (==), (<), (<=), (>), (>=))
import qualified Prelude
import Primitives.IntToken
import Primitives.StringToken

testCases :: [(String, IO ())]
testCases =
    [ ("symbolic-length", runProof $ do
        left <- newStringToken
        right <- newStringToken
        ensure (stringLength left >= 0)
        ensure (stringLength (left ++ right) == stringLength left + stringLength right))

    , ("symbolic-prefix-and-suffix", runProof $ do
        left <- newStringToken
        right <- newStringToken
        let joined = left ++ right
            boundary = stringLength left
        ensure (sameString (slice 0 boundary joined) left)
        ensure (sameString (sliceFrom boundary joined) right))

    , ("cross-piece-slice", runProof $ do
        left <- newStringToken
        right <- newStringToken
        assume (stringLength left >= 1)
        assume (stringLength right >= 1)
        let boundary = stringLength left
            start = boundary - 1
        ensure (sameString (slice start (boundary + 1) (left ++ right))
            (sliceFrom start left ++ slice 0 1 right)))

    , ("rejoin-at-symbolic-index", runProof $ do
        original <- newStringToken
        boundary <- newIntToken
        ensure (sameString (slice 0 boundary original ++ sliceFrom boundary original) original))

    , ("empty-and-clipped-slices", runProof $ do
        left <- newStringToken
        right <- newStringToken
        assume (stringLength left == 0)
        ensure (sameString left (slice 4 2 right))
        ensure (sameString (slice (-3) (stringLength right + 2) right) right)
        ensure (stringLength (sliceFrom (stringLength right + 1) right) == 0))

    , ("write-and-read-back", runProof $ do
        original <- newStringToken
        bytes <- newStringToken
        offset <- newIntToken
        let (oldOffset, _) = split (>= 0) offset
            newOffset = oldOffset + stringLength bytes
            written = slice 0 oldOffset original ++ bytes ++ sliceFrom newOffset original
        assume (offset <= stringLength original)
        ensure (sameString (slice oldOffset newOffset written) bytes)
        ensure (sameString (sliceFrom newOffset written) (sliceFrom newOffset original)))

    , ("slice-retains-branch-guard", expectResults [Unreachable, Unreachable] $ do
        original <- newStringToken
        offset <- newIntToken
        assume (offset < 0)
        let (nonnegative, _) = split (>= 0) offset
            prefix = slice 0 nonnegative original
        ensure (sameString prefix prefix)
        ensure (stringLength prefix >= 0))

    , ("unrelated-sources", expectResults [Inconclusive] $ do
        left <- newStringToken
        right <- newStringToken
        assume (stringLength left == 1)
        assume (stringLength right == 1)
        ensure (sameString left right))

    , ("different-lengths", do
        results <- checkProof $ do
            left <- newStringToken
            right <- newStringToken
            assume (stringLength left == 0)
            assume (stringLength right == 1)
            ensure (sameString left right)
        case results of
            [Refuted _] -> pure ()
            _ -> fail ("expected a length counterexample, got " Prelude.++ show results))
    ]

expectResults :: [ProofResult] -> Proof () -> IO ()
expectResults expected program = do
    actual <- checkProof program
    if actual Prelude.== expected
        then pure ()
        else fail ("expected " Prelude.++ show expected Prelude.++ ", got " Prelude.++ show actual)
