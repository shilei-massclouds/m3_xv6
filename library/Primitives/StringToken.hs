{-# LANGUAGE DataKinds #-}
{-# LANGUAGE FlexibleInstances #-}
{-# LANGUAGE MultiParamTypeClasses #-}

module Primitives.StringToken
    ( StringToken
    , StringEquality
    , newStringToken
    , newStringTokenOfLength
    , repeatByte
    , stringTokenID
    , falseStringToken
    , (++)
    , stringLength
    , slice
    , sliceFrom
    , sameString
    , selectString
    , TokenRefinement(refineBy)
    ) where

import Prelude hiding ((++), (==))
import qualified Prelude
import Data.List (mapAccumL)
import qualified Data.SBV as SBV
import GHC.Records (HasField(getField))
import Primitives.ID (newID)
import Primitives.ID.Internal (ID(..))
import Primitives.IntToken.Internal
    (IntToken(..), Predicate(..), Proof, TokenEquality((==)), TokenRefinement(refineBy), selectInt)
import qualified Primitives.IntToken.Internal as Int

data StringToken
    = StringToken [Piece] SBV.SBool (Maybe ID)
    | StringChoice Predicate StringToken StringToken

data Piece = Piece ID IntToken IntToken

type StringEquality = Predicate

selectString :: Predicate -> StringToken -> StringToken -> StringToken
selectString = StringChoice

stringGuard :: StringToken -> SBV.SBool
stringGuard (StringToken _ guard _) = guard
stringGuard (StringChoice (Predicate condition conditionGuard) left right) =
    conditionGuard SBV..&& (condition SBV..=> stringGuard left)
        SBV..&& (SBV.sNot condition SBV..=> stringGuard right)

restrictToken :: SBV.SBool -> StringToken -> StringToken
restrictToken extra (StringToken pieces guard identity) =
    StringToken pieces (extra SBV..&& guard) identity
restrictToken extra (StringChoice (Predicate condition conditionGuard) left right) =
    StringChoice (Predicate condition (extra SBV..&& conditionGuard)) left right

stringTokenID :: StringToken -> Maybe ID
stringTokenID (StringToken _ _ identity) = identity
stringTokenID (StringChoice _ _ _) = Nothing

-- A string with an unsatisfiable guard; see falseIntToken.
falseStringToken :: StringToken
falseStringToken = StringToken [] (SBV.literal False) Nothing

instance TokenRefinement StringToken where
    refineBy matches token =
        let Predicate condition conditionGuard = matches token
            sharedGuard = stringGuard token SBV..&& conditionGuard
        in ( restrictToken (sharedGuard SBV..&& condition) token
           , restrictToken (sharedGuard SBV..&& SBV.sNot condition) token
           )

newStringToken :: Proof StringToken
newStringToken = do
    source <- newID
    let ID sourceNumber = source
    size <- Int.symbolicInt Nothing ("string" Prelude.++ show sourceNumber Prelude.++ ".len")
    Int.assume (size Int.>= 0)
    pure (StringToken [Piece source 0 size] (SBV.literal True) (Just source))

-- A fixed-length symbolic string: `size` bytes drawn from a fresh symbolic
-- source, so the content is unknown but the length is exact. The length is
-- itself a token, so it may be symbolic; its guard flows through the piece.
newStringTokenOfLength :: IntToken -> Proof StringToken
newStringTokenOfLength size = do
    source <- newID
    pure (StringToken [Piece source 0 size] (SBV.literal True) (Just source))

repeatByte :: Int -> IntToken -> StringToken
repeatByte byte (IntToken size sizeGuard _) =
    let lengthToken = IntToken size sizeGuard Nothing
        upper = maxBoundToken 0 lengthToken
    in StringToken [Piece (byteID byte) 0 upper] sizeGuard Nothing

byteID :: Int -> ID
byteID byte
    | byte < 0 || byte > 255 = error "repeatByte expects a byte in the range 0..255"
    | otherwise = ID (negate (toInteger byte + 2))

infixr 5 ++

(++) :: StringToken -> StringToken -> StringToken
left ++ right = case (left, right) of
    (StringChoice predicate leftLeft leftRight, _) ->
        StringChoice predicate (leftLeft ++ right) (leftRight ++ right)
    (_, StringChoice predicate rightLeft rightRight) ->
        StringChoice predicate (left ++ rightLeft) (left ++ rightRight)
    (StringToken leftPieces leftGuard _, StringToken rightPieces rightGuard _) ->
        StringToken (foldr prependPiece rightPieces leftPieces) (leftGuard SBV..&& rightGuard) Nothing

stringLength :: StringToken -> IntToken
stringLength (StringToken pieces guard _) =
    let IntToken size boundsGuard _ = sum (map pieceLength pieces)
    in IntToken size (guard SBV..&& boundsGuard) Nothing
stringLength (StringChoice predicate left right) =
    selectInt predicate (stringLength left) (stringLength right)

instance HasField "len" StringToken IntToken where
    getField = stringLength

pieceLength :: Piece -> IntToken
pieceLength (Piece _ lower upper) = upper - lower

slice :: IntToken -> IntToken -> StringToken -> StringToken
slice start end token = case token of
    StringToken pieces guard _ -> sliceToken start end pieces guard
    StringChoice predicate left right ->
        StringChoice predicate (slice start end left) (slice start end right)

sliceToken :: IntToken -> IntToken -> [Piece] -> SBV.SBool -> StringToken
sliceToken (IntToken start startGuard _) (IntToken end endGuard _) pieces guard =
    let lower = IntToken start (SBV.literal True) Nothing
        upper = maxBoundToken lower (IntToken end (SBV.literal True) Nothing)
        (_, clipped) = mapAccumL (slicePiece lower upper) 0 pieces
    in StringToken (foldr prependPiece [] clipped) (guard SBV..&& startGuard SBV..&& endGuard) Nothing

sliceFrom :: IntToken -> StringToken -> StringToken
sliceFrom start token = case token of
    StringToken _ _ _ -> slice start (stringLength token) token
    StringChoice predicate left right ->
        StringChoice predicate (sliceFrom start left) (sliceFrom start right)

slicePiece :: IntToken -> IntToken -> IntToken -> Piece -> (IntToken, Piece)
slicePiece start end offset piece@(Piece source lower _) =
    let width = pieceLength piece
        toSource index = lower + maxBoundToken 0 (minBoundToken width (index - offset))
    in (offset + width, Piece source (toSource start) (toSource end))

minBoundToken, maxBoundToken :: IntToken -> IntToken -> IntToken
minBoundToken = Int.combine (\left right -> SBV.ite (left SBV..<= right) left right)
maxBoundToken = Int.combine (\left right -> SBV.ite (left SBV..>= right) left right)

prependPiece :: Piece -> [Piece] -> [Piece]
prependPiece piece@(Piece source lower upper) rest
    | knownEqual lower upper = rest
    | otherwise = case rest of
        Piece nextSource nextLower nextUpper : remaining
            | source Prelude.== nextSource && knownEqual upper nextLower ->
                Piece source lower nextUpper : remaining
        _ -> piece : rest

knownEqual :: IntToken -> IntToken -> Bool
knownEqual left right = SBV.unliteral (intValue left SBV..== intValue right) Prelude.== Just True

sameString :: StringToken -> StringToken -> StringEquality
sameString = (==)

instance TokenEquality StringToken where
    left == right = case (left, right) of
        (StringChoice predicate leftLeft leftRight, _) ->
            choiceEqual predicate leftLeft leftRight right
        (_, StringChoice predicate rightLeft rightRight) ->
            choiceEqual predicate rightLeft rightRight left
        (StringToken leftPieces leftGuard _, StringToken rightPieces rightGuard _) ->
            let sameLength = intValue (stringLengthToken leftPieces leftGuard) SBV..== intValue (stringLengthToken rightPieces rightGuard)
                sameOrigins = SBV.sAnd [agree leftPiece rightPiece
                                      | leftPiece <- positioned leftPieces
                                      , rightPiece <- positioned rightPieces]
            in Predicate (sameLength SBV..&& sameOrigins) (leftGuard SBV..&& rightGuard)

choiceEqual :: Predicate -> StringToken -> StringToken -> StringToken -> Predicate
choiceEqual (Predicate condition conditionGuard) left right other =
    let Predicate leftCondition leftGuard = left == other
        Predicate rightCondition rightGuard = right == other
    in Predicate (SBV.ite condition leftCondition rightCondition)
                 (conditionGuard SBV..&& (condition SBV..=> leftGuard)
                     SBV..&& (SBV.sNot condition SBV..=> rightGuard))

stringLengthToken :: [Piece] -> SBV.SBool -> IntToken
stringLengthToken pieces guard =
    let IntToken size boundsGuard _ = sum (map pieceLength pieces)
    in IntToken size (guard SBV..&& boundsGuard) Nothing

data PositionedPiece = PositionedPiece ID SBV.SInteger SBV.SInteger SBV.SInteger

positioned :: [Piece] -> [PositionedPiece]
positioned = snd . mapAccumL place 0
  where
    place offset piece@(Piece source lower _) =
        let end = offset + intValue (pieceLength piece)
        in (end, PositionedPiece source offset end (intValue lower - offset))

agree :: PositionedPiece -> PositionedPiece -> SBV.SBool
agree (PositionedPiece leftSource leftStart leftEnd leftDelta)
      (PositionedPiece rightSource rightStart rightEnd rightDelta) =
    let noOverlap = (leftStart SBV..>= rightEnd) SBV..|| (rightStart SBV..>= leftEnd)
            SBV..|| (leftStart SBV..== leftEnd) SBV..|| (rightStart SBV..== rightEnd)
        sameSource = SBV.literal (leftSource Prelude.== rightSource) SBV..&& (leftDelta SBV..== rightDelta)
    in noOverlap SBV..|| sameSource

intValue :: IntToken -> SBV.SInteger
intValue (IntToken value _ _) = value
