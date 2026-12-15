{-# LANGUAGE OverloadedRecordDot #-}

module Primitives.StringTokenScenarios (testCases) where

import Prelude hiding ((++), (==), (/=), (>=))
import Primitives.IntToken
import Primitives.StringToken

testCases :: [(String, IO ())]
testCases = [("compose-and-refine", composeAndRefine)]

composeAndRefine :: IO ()
composeAndRefine = runProof $ do
    prefix <- newStringToken
    suffix <- newStringToken

    let joined = prefix ++ suffix
    ensure (joined == (prefix ++ suffix))

    number <- newIntToken
    let (oldOffset, _) = refineBy (>= 0) number
    let newOffset = oldOffset + suffix.len
    let written = slice 0 oldOffset prefix ++ suffix ++ sliceFrom newOffset prefix
    ensure (newOffset == oldOffset + suffix.len)
    ensure (written == (slice 0 oldOffset prefix ++ suffix ++ sliceFrom newOffset prefix))

    ensure (slice 0 2 prefix ++ slice 2 4 prefix == slice 0 4 prefix)
    ensure (slice 0 0 prefix == slice 0 0 suffix)
    let (longPrefix, _) = refineBy (\token -> token.len >= 2) prefix
    ensure (slice 0 1 longPrefix /= slice 1 2 longPrefix)
