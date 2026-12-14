{-# LANGUAGE GeneralizedNewtypeDeriving #-}

module Primitives.IntToken.Internal where

import Prelude hiding ((==), (/=), (<), (<=), (>), (>=))
import qualified Prelude
import Control.Monad.Trans.Class (lift)
import Control.Monad.Trans.State.Strict (StateT, modify', runStateT)
import qualified Data.SBV as SBV
import qualified Data.SBV.Control as SMT

data IntToken = IntToken SBV.SInteger SBV.SBool

data Predicate = Predicate SBV.SBool SBV.SBool

instance Num IntToken where
    (+) = combine (+)
    (-) = combine (-)
    (*) = combine (*)
    negate = transform negate
    abs = transform abs
    signum = transform signum
    fromInteger value = IntToken (SBV.literal value) (SBV.literal True)

combine :: (SBV.SInteger -> SBV.SInteger -> SBV.SInteger) -> IntToken -> IntToken -> IntToken
combine operation (IntToken left leftGuard) (IntToken right rightGuard) =
    IntToken (operation left right) (leftGuard SBV..&& rightGuard)

transform :: (SBV.SInteger -> SBV.SInteger) -> IntToken -> IntToken
transform operation (IntToken value guard) = IntToken (operation value) guard

comparison :: (SBV.SInteger -> SBV.SInteger -> SBV.SBool) -> IntToken -> IntToken -> Predicate
comparison operation (IntToken left leftGuard) (IntToken right rightGuard) =
    Predicate (operation left right) (leftGuard SBV..&& rightGuard)

infix 4 ==, /=, <, <=, >, >=

class TokenEquality token where
    (==), (/=) :: token -> token -> Predicate
    left /= right = case left == right of
        Predicate condition guard -> Predicate (SBV.sNot condition) guard

instance TokenEquality IntToken where
    (==) = comparison (SBV..==)

(<), (<=), (>), (>=) :: IntToken -> IntToken -> Predicate
(<)  = comparison (SBV..<)
(<=) = comparison (SBV..<=)
(>)  = comparison (SBV..>)
(>=) = comparison (SBV..>=)

class TokenRefinement token where
    refineBy :: (token -> Predicate) -> token -> (token, token)

instance TokenRefinement IntToken where
    refineBy matches token@(IntToken value tokenGuard) =
        let (matched, unmatched) = refinementGuards tokenGuard (matches token)
        in (IntToken value matched, IntToken value unmatched)

refinementGuards :: SBV.SBool -> Predicate -> (SBV.SBool, SBV.SBool)
refinementGuards tokenGuard (Predicate condition conditionGuard) =
    let sharedGuard = tokenGuard SBV..&& conditionGuard
    in (sharedGuard SBV..&& condition, sharedGuard SBV..&& SBV.sNot condition)

data ProofResult
    = Proved
    | Refuted [(String, Integer)]
    | Unreachable
    | InconsistentAssumptions
    | Inconclusive
    deriving (Eq, Show)

newtype Proof result = Proof (StateT ProofState SBV.Symbolic result)
    deriving (Functor, Applicative, Monad)

data ProofState = ProofState
    { proofInputs :: [(String, SBV.SInteger)]
    , proofPremises :: SBV.SBool
    , proofObligations :: [Obligation]
    , proofNextSource :: Integer
    }

data Obligation = Obligation [(String, SBV.SInteger)] SBV.SBool Predicate

newIntToken :: Proof IntToken
newIntToken = input "unnamed"

input :: String -> Proof IntToken
input label = Proof $ do
    value <- lift SBV.sInteger_
    modify' $ \state -> state {proofInputs = (label, value) : proofInputs state}
    pure (IntToken value (SBV.literal True))

assume :: Predicate -> Proof ()
assume (Predicate condition guard) = Proof $ modify' $ \state ->
    state {proofPremises = proofPremises state SBV..&& guard SBV..&& condition}

class Assertion condition where
    ensure :: condition -> Proof ()

instance Assertion Predicate where
    ensure predicate = Proof $ modify' $ \state ->
        let obligation = Obligation (proofInputs state) (proofPremises state) predicate
        in state {proofObligations = obligation : proofObligations state}

checkProof :: Proof () -> IO [ProofResult]
checkProof (Proof program) = SBV.runSMTWith SBV.z3 $ do
    ((), state) <- runStateT program (ProofState [] (SBV.literal True) [] 0)
    SMT.query $ traverse checkObligation (reverse (proofObligations state))

checkObligation :: Obligation -> SMT.Query ProofResult
checkObligation (Obligation inputs premises (Predicate conclusion guard)) = do
    premiseStatus <- SMT.checkSatAssuming [premises]
    case premiseStatus of
        SMT.Unsat -> pure InconsistentAssumptions
        SMT.Sat -> do
            branchStatus <- SMT.checkSatAssuming [premises, guard]
            case branchStatus of
                SMT.Unsat -> pure Unreachable
                SMT.Sat -> checkConclusion [premises, guard] inputs conclusion
                _ -> pure Inconclusive
        _ -> pure Inconclusive

checkConclusion :: [SBV.SBool] -> [(String, SBV.SInteger)] -> SBV.SBool -> SMT.Query ProofResult
checkConclusion context inputs conclusion = do
    result <- SMT.checkSatAssuming (SBV.sNot conclusion : context)
    case result of
        SMT.Unsat -> pure Proved
        SMT.Sat -> Refuted <$> traverse readInput (reverse inputs)
        _ -> pure Inconclusive
  where
    readInput (label, value) = do
        concrete <- SMT.getValue value
        pure (label, concrete)

runProof :: Proof () -> IO ()
runProof program = do
    results <- checkProof program
    let failures = [(index, result) | (index, result) <- zip [1 :: Int ..] results, result Prelude./= Proved]
    case failures of
        [] -> pure ()
        _ -> fail ("Proof assertions failed: " ++ show failures)
