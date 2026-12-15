{-# LANGUAGE OverloadedRecordDot #-}

module Primitives.IDSpec (testCases) where

import Prelude hiding ((++), (==), (/=), (>=))
import qualified Prelude
import Data.List (tails)
import Primitives.ID (newID)
import Primitives.IntToken
import Primitives.StringToken

testCases :: [(String, IO ())]
testCases =
    [ ("shared-identity-allocation", expectProved 15 $ do
        objectID <- newID
        firstInt <- newIntToken
        firstString <- newStringToken
        secondInt <- newIntToken
        secondString <- newStringToken
        namedInt <- input "named"
        case sequence [Just objectID, intTokenID firstInt, stringTokenID firstString,
                       intTokenID secondInt, stringTokenID secondString, intTokenID namedInt] of
            Just identities -> sequence_
                [ensure (left /= right) | left : remaining <- tails identities, right <- remaining]
            Nothing -> pure ())

    , ("aliases-and-refinements-keep-identity", expectProved 4 $ do
        number <- newIntToken
        text <- newStringToken
        let numberAlias = number
            textAlias = text
            (nonnegative, negative) = refineBy (>= 0) numberAlias
            (nonempty, empty) = refineBy (\token -> token.len >= 1) textAlias
            numbers = map intTokenID [number, nonnegative, negative]
            texts = map stringTokenID [text, nonempty, empty]
        case traverse sequence [numbers, texts] of
            Just [[numberID, nonnegativeID, negativeID], [textID, nonemptyID, emptyID]] -> do
                ensure (numberID == nonnegativeID)
                ensure (numberID == negativeID)
                ensure (textID == nonemptyID)
                ensure (textID == emptyID)
            _ -> pure ())

    , ("derived-expressions-have-no-new-identity", expectProved 2 $ do
        number <- newIntToken
        text <- newStringToken
        let empty = slice 0 0 text
            joined = empty ++ text
            difference = number - number
        case [intTokenID 0, intTokenID difference, intTokenID text.len,
              stringTokenID empty, stringTokenID joined] of
            [Nothing, Nothing, Nothing, Nothing, Nothing] -> do
                ensure (difference == 0)
                ensure (joined == text)
            _ -> pure ())
    ]

expectProved :: Int -> Proof () -> IO ()
expectProved count program = do
    results <- checkProof program
    if results Prelude.== replicate count Proved
        then pure ()
        else fail ("expected " Prelude.++ show count Prelude.++ " proofs, got " Prelude.++ show results)
