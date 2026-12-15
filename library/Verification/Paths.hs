{-# LANGUAGE GeneralizedNewtypeDeriving #-}

module Verification.Paths (Paths, Choice, branch, forPaths, forSelectedPath, onPath) where

import Control.Monad.Trans.Cont (ContT(..))
import Control.Monad.Trans.Class (lift)
import Control.Monad.Trans.State.Strict (StateT(..))
import qualified Data.SBV as SBV
import Primitives.IntToken.Internal (Predicate(..), Proof, ensure, underPath)

type Choice = (Int, Int)

newtype Paths result = Paths (StateT (Maybe [Choice]) (ContT () Proof) result)
    deriving (Functor, Applicative, Monad)

forPaths :: Paths result -> (result -> Proof ()) -> Proof ()
forPaths = runPaths Nothing

forSelectedPath :: [Choice] -> Paths result -> (result -> Proof ()) -> Proof ()
forSelectedPath choices = runPaths (Just choices)

runPaths :: Maybe [Choice] -> Paths result -> (result -> Proof ()) -> Proof ()
runPaths selected (Paths paths) continue = runContT (runStateT paths selected) $ \(result, remaining) ->
    case remaining of
        Just (_ : _) -> error "Selected path has unused choices"
        _ -> continue result

onPath :: Proof result -> Paths result
onPath = Paths . lift . lift

branch :: Int -> Predicate -> Paths result -> Paths result -> Paths result
branch point (Predicate condition guard) (Paths yes) (Paths no) = Paths $ StateT $ \selected -> ContT $ \continue -> do
    ensure (Predicate guard (SBV.literal True))
    let follow arm pathCondition remaining = underPath pathCondition (runContT (runStateT arm remaining) continue)
    case selected of
        Nothing -> do
            follow yes condition Nothing
            follow no (SBV.sNot condition) Nothing
        Just ((selectedPoint, arm) : rest)
            | selectedPoint == point && arm == 1 -> follow yes condition (Just rest)
            | selectedPoint == point && arm == 2 -> follow no (SBV.sNot condition) (Just rest)
        _ -> error ("Invalid path selection at point " ++ show point)
