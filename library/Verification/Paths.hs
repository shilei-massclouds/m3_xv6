{-# LANGUAGE GeneralizedNewtypeDeriving #-}

module Verification.Paths
    ( Paths, Choice, branch, chooseStep, forPaths, forSelectedPath, onPath, checkTraces, stopAtLimit, stopWaiting
    ) where

import Control.Monad.Trans.Cont (ContT(..))
import Control.Monad.Trans.Class (lift)
import Control.Monad.Trans.State.Strict (StateT(..))
import Data.List (groupBy)
import qualified Data.SBV as SBV
import Primitives.IntToken.Internal
    (Predicate(..), Proof, ProofResult(..), checkLabeledProof, ensure, underPath, withProofLabel, recordStopped)

type Choice = (Int, Int)

data Trace = Trace (Maybe [String]) [String]

newtype Paths result = Paths (StateT Trace (ContT () Proof) result)
    deriving (Functor, Applicative, Monad)

forPaths :: Paths result -> (result -> Proof ()) -> Proof ()
forPaths paths continue = runPaths Nothing paths (const continue)

forSelectedPath :: [Choice] -> Paths result -> (result -> Proof ()) -> Proof ()
forSelectedPath choices paths continue = runPaths (Just (map branchName choices)) paths (const continue)

runPaths :: Maybe [String] -> Paths result -> ([String] -> result -> Proof ()) -> Proof ()
runPaths selected (Paths paths) continue = runContT (runStateT paths (Trace selected [])) $ \(result, Trace remaining trace) ->
    case remaining of
        Just (_ : _) -> error ("Replay has unused decisions: " ++ show remaining)
        _ -> continue (reverse trace) result

onPath :: Proof result -> Paths result
onPath = Paths . lift . lift

branch :: Int -> Predicate -> Paths result -> Paths result -> Paths result
branch point (Predicate condition guard) yes no = do
    onPath (ensure (Predicate guard (SBV.literal True)))
    decide (filter (\(_, feasible, _) -> SBV.unliteral feasible /= Just False)
        [(branchName (point, 1), condition, yes), (branchName (point, 2), SBV.sNot condition, no)])

-- Terminate this path without executing the caller's postconditions.
stopAtLimit :: Int -> Paths result
stopAtLimit limit = stopPath (StepLimitReached limit) "Replay extends beyond the step limit; increase MAX_STEPS"

stopWaiting :: Paths result
stopWaiting = stopPath WaitingStalled "Replay has unused decisions after waiting stalled"

stopPath :: ProofResult -> String -> Paths result
stopPath result message = Paths $ StateT $ \(Trace remaining trace) -> ContT $ \_ ->
    case remaining of
        Just (_ : _) -> error message
        _ -> recordStopped (unwords (reverse trace)) result

branchName :: Choice -> String
branchName (point, arm) = "P" ++ show point ++ "B" ++ show arm

chooseStep :: [(String, Paths result)] -> Paths result
chooseStep options = decide [(name, SBV.literal True, path) | (name, path) <- options]

decide :: [(String, SBV.SBool, Paths result)] -> Paths result
decide options = Paths $ StateT $ \(Trace selected trace) -> ContT $ \continue -> do
    let follow remaining (name, condition, Paths arm) =
            underPath condition (runContT (runStateT arm (Trace remaining (name : trace))) continue)
    case selected of
        Nothing -> mapM_ (follow Nothing) options
        Just (selectedName : rest) -> case filter (\(name, _, _) -> name == selectedName) options of
            [option] -> follow (Just rest) option
            _ -> error ("Invalid replay decision: " ++ selectedName ++ "; expected " ++ show names)
        Just [] -> error ("Replay is missing a decision; expected " ++ show names)
  where
    names = [name | (name, _, _) <- options]

checkTraces :: Maybe [String] -> Paths [Predicate] -> IO ([ProofResult], [(String, [ProofResult])])
checkTraces selected paths = do
    results <- checkLabeledProof $ runPaths selected paths $ \trace assertions ->
        withProofLabel (unwords trace) $ case assertions of
            [] -> ensure (Predicate (SBV.literal True) (SBV.literal True))
            _ -> mapM_ ensure assertions
    let setup = [result | (Nothing, result) <- results]
        tagged = [(trace, result) | (Just trace, result) <- results]
        groups = groupBy (\left right -> fst left == fst right) tagged
    pure (setup, [(trace, result : map snd rest) | (trace, result) : rest <- groups])
