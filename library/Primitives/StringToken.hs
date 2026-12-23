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
    , (++)
    , stringLength
    , slice
    , sliceFrom
    , sameString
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
    (IntToken(..), Predicate(..), Proof, TokenEquality((==)), TokenRefinement(refineBy))
import qualified Primitives.IntToken.Internal as Int

data StringToken = StringToken [Piece] SBV.SBool (Maybe ID)

data Piece = Piece ID IntToken IntToken

type StringEquality = Predicate

stringTokenID :: StringToken -> Maybe ID
stringTokenID (StringToken _ _ identity) = identity

instance TokenRefinement StringToken where
    refineBy matches token@(StringToken pieces tokenGuard identity) =
        let (matched, unmatched) = Int.refinementGuards tokenGuard (matches token)
        in (StringToken pieces matched identity, StringToken pieces unmatched identity)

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
StringToken left leftGuard _ ++ StringToken right rightGuard _ =
    StringToken (foldr prependPiece right left) (leftGuard SBV..&& rightGuard) Nothing

stringLength :: StringToken -> IntToken
stringLength (StringToken pieces guard _) =
    let IntToken size boundsGuard _ = sum (map pieceLength pieces)
    in IntToken size (guard SBV..&& boundsGuard) Nothing

instance HasField "len" StringToken IntToken where
    getField = stringLength

pieceLength :: Piece -> IntToken
pieceLength (Piece _ lower upper) = upper - lower

slice :: IntToken -> IntToken -> StringToken -> StringToken
slice (IntToken start startGuard _) (IntToken end endGuard _) (StringToken pieces guard _) =
    let lower = IntToken start (SBV.literal True) Nothing
        upper = maxBoundToken lower (IntToken end (SBV.literal True) Nothing)
        (_, clipped) = mapAccumL (slicePiece lower upper) 0 pieces
    in StringToken (foldr prependPiece [] clipped) (guard SBV..&& startGuard SBV..&& endGuard) Nothing

sliceFrom :: IntToken -> StringToken -> StringToken
sliceFrom start token = slice start (stringLength token) token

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
    left@(StringToken leftPieces leftGuard _) == right@(StringToken rightPieces rightGuard _) =
        let sameLength = intValue (stringLength left) SBV..== intValue (stringLength right)
            sameOrigins = SBV.sAnd [agree leftPiece rightPiece
                                  | leftPiece <- positioned leftPieces
                                  , rightPiece <- positioned rightPieces]
        in Predicate (sameLength SBV..&& sameOrigins) (leftGuard SBV..&& rightGuard)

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
