{-# LANGUAGE DataKinds #-}
{-# LANGUAGE FlexibleInstances #-}
{-# LANGUAGE MultiParamTypeClasses #-}

module Primitives.StringToken
    ( StringToken
    , StringEquality
    , newStringToken
    , (++)
    , stringLength
    , slice
    , sliceFrom
    , sameString
    , TokenRefinement(refineBy)
    ) where

import Prelude hiding ((++), (==))
import qualified Prelude
import Control.Monad.Trans.State.Strict (gets, modify')
import Data.List (mapAccumL)
import qualified Data.SBV as SBV
import GHC.Records (HasField(getField))
import Primitives.IntToken.Internal
    (IntToken(..), Predicate(..), Proof(..), TokenEquality((==)), TokenRefinement(refineBy))
import qualified Primitives.IntToken.Internal as Int

data StringToken = StringToken [Piece] SBV.SBool

data Piece = Piece Integer IntToken IntToken

type StringEquality = Predicate

instance TokenRefinement StringToken where
    refineBy matches token@(StringToken pieces tokenGuard) =
        let (matched, unmatched) = Int.refinementGuards tokenGuard (matches token)
        in (StringToken pieces matched, StringToken pieces unmatched)

newStringToken :: Proof StringToken
newStringToken = do
    source <- Proof $ do
        next <- gets Int.proofNextSource
        modify' $ \state -> state {Int.proofNextSource = next + 1}
        pure next
    size <- Int.input ("string" Prelude.++ show source Prelude.++ ".len")
    Int.assume (size Int.>= 0)
    pure (StringToken [Piece source 0 size] (SBV.literal True))

infixr 5 ++

(++) :: StringToken -> StringToken -> StringToken
StringToken left leftGuard ++ StringToken right rightGuard =
    StringToken (foldr prependPiece right left) (leftGuard SBV..&& rightGuard)

stringLength :: StringToken -> IntToken
stringLength (StringToken pieces guard) =
    let IntToken size boundsGuard = sum (map pieceLength pieces)
    in IntToken size (guard SBV..&& boundsGuard)

instance HasField "len" StringToken IntToken where
    getField = stringLength

pieceLength :: Piece -> IntToken
pieceLength (Piece _ lower upper) = upper - lower

slice :: IntToken -> IntToken -> StringToken -> StringToken
slice (IntToken start startGuard) (IntToken end endGuard) (StringToken pieces guard) =
    let lower = IntToken start (SBV.literal True)
        upper = maxBoundToken lower (IntToken end (SBV.literal True))
        (_, clipped) = mapAccumL (slicePiece lower upper) 0 pieces
    in StringToken (foldr prependPiece [] clipped) (guard SBV..&& startGuard SBV..&& endGuard)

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
    left@(StringToken leftPieces leftGuard) == right@(StringToken rightPieces rightGuard) =
        let sameLength = intValue (stringLength left) SBV..== intValue (stringLength right)
            sameOrigins = SBV.sAnd [agree leftPiece rightPiece
                                  | leftPiece <- positioned leftPieces
                                  , rightPiece <- positioned rightPieces]
        in Predicate (sameLength SBV..&& sameOrigins) (leftGuard SBV..&& rightGuard)

data PositionedPiece = PositionedPiece Integer SBV.SInteger SBV.SInteger SBV.SInteger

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
intValue (IntToken value _) = value
