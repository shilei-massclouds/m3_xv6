{-# LANGUAGE OverloadedRecordDot #-}

module Primitives.StringTokenSpec (testCases) where

import Prelude hiding ((++), (==), (/=), (<), (<=), (>), (>=))
import qualified Prelude
import Primitives.IntToken
import Primitives.StringToken

testCases :: [(String, IO ())]
testCases =
    [ ("symbolic-length", runProof $ do
        left <- newStringToken
        right <- newStringToken
        ensure (left.len >= 0)
        ensure ((left ++ right).len == left.len + right.len))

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
        ensure (slice 0 boundary original ++ sliceFrom boundary original == original))

    , ("adjacent-same-source", runProof $ do
        original <- newStringToken
        ensure (slice 0 2 original ++ slice 2 4 original == slice 0 4 original)
        assume (original.len >= 4)
        ensure (slice 0 2 original ++ slice 3 4 original /= slice 0 3 original))

    , ("empty-and-clipped-slices", runProof $ do
        left <- newStringToken
        right <- newStringToken
        ensure (slice 0 0 left == slice 0 0 right)
        assume (stringLength left == 0)
        ensure (sameString left (slice 4 2 right))
        ensure (sameString (slice (-3) (stringLength right + 2) right) right)
        ensure (stringLength (sliceFrom (stringLength right + 1) right) == 0))

    , ("write-and-read-back", runProof $ do
        original <- newStringToken
        bytes <- newStringToken
        offset <- newIntToken
        let (oldOffset, _) = refineBy (>= 0) offset
            newOffset = oldOffset + stringLength bytes
            written = slice 0 oldOffset original ++ bytes ++ sliceFrom newOffset original
        assume (offset <= stringLength original)
        ensure (sameString (slice oldOffset newOffset written) bytes)
        ensure (sameString (sliceFrom newOffset written) (sliceFrom newOffset original)))

    , ("slice-retains-branch-guard", expectResults [Unreachable, Unreachable] $ do
        original <- newStringToken
        offset <- newIntToken
        assume (offset < 0)
        let (nonnegative, _) = refineBy (>= 0) offset
            prefix = slice 0 nonnegative original
        ensure (sameString prefix prefix)
        ensure (stringLength prefix >= 0))

    , ("independent-sources-are-not-necessarily-equal-or-different", do
        results <- checkProof $ do
            left <- newStringToken
            right <- newStringToken
            ensure (left == right)
            ensure (left /= right)
        case results of
            [Refuted _, Refuted _] -> pure ()
            _ -> fail ("expected two counterexamples, got " Prelude.++ show results))

    , ("unrelated-nonempty-sources", runProof $ do
        left <- newStringToken
        right <- newStringToken
        assume (stringLength left == 1)
        assume (stringLength right == 1)
        ensure (left /= right))

    , ("same-source-different-offsets", runProof $ do
        original <- newStringToken
        let (longEnough, shorter) = refineBy (\token -> token.len >= 2) original
        ensure (longEnough.len >= 2)
        ensure (shorter.len < 2)
        ensure (longEnough == original)
        ensure (shorter == original)
        ensure (slice 0 1 longEnough /= slice 1 2 longEnough))

    , ("string-refinement-keeps-constraints-local", do
        results <- checkProof $ do
            original <- newStringToken
            let (longEnough, shorter) = refineBy (\token -> token.len >= 2) original
            ensure (original.len >= 2)
            ensure ((longEnough ++ shorter).len >= 0)
        case results of
            [Refuted _, Unreachable] -> pure ()
            _ -> fail ("expected an unguarded counterexample and an unreachable branch, got " Prelude.++ show results))

    , ("equality-as-a-premise", runProof $ do
        left <- newStringToken
        right <- newStringToken
        assume (left == right)
        ensure (left.len == 0)
        ensure (right.len == 0))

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

    , ("symbolic-choice", runProof $ do
        selector <- newIntToken
        left <- newStringToken
        right <- newStringToken
        assume (stringLength left == 2)
        assume (stringLength right == 3)
        let condition = selector == 0
            chosen = selectString condition left right
        ensure (chosen.len == stringLength (selectString condition left right))
        ensure (sameString (slice 0 1 chosen)
            (selectString condition (slice 0 1 left) (slice 0 1 right)))
        ensure ((chosen == left) .||. (chosen == right))
        let (selected, _) = refineBy (\token -> token.len <= 2) chosen
        ensure (selected.len <= 2)
        ensure (sameString (selectString condition left left) left))
    ]

expectResults :: [ProofResult] -> Proof () -> IO ()
expectResults expected program = do
    actual <- checkProof program
    if actual Prelude.== expected
        then pure ()
        else fail ("expected " Prelude.++ show expected Prelude.++ ", got " Prelude.++ show actual)
