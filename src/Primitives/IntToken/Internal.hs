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

(==), (/=), (<), (<=), (>), (>=) :: IntToken -> IntToken -> Predicate
(==) = comparison (SBV..==)
(/=) = comparison (SBV../=)
(<)  = comparison (SBV..<)
(<=) = comparison (SBV..<=)
(>)  = comparison (SBV..>)
(>=) = comparison (SBV..>=)

split :: (IntToken -> Predicate) -> IntToken -> (IntToken, IntToken)
split matches token@(IntToken value tokenGuard) =
    let Predicate condition conditionGuard = matches token
        sharedGuard = tokenGuard SBV..&& conditionGuard
    in ( IntToken value (sharedGuard SBV..&& condition)
       , IntToken value (sharedGuard SBV..&& SBV.sNot condition)
       )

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

data Obligation = Obligation [(String, SBV.SInteger)] SBV.SBool SBV.SBool Conclusion

data Conclusion
    = Exact SBV.SBool
    | Approximate SBV.SBool SBV.SBool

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
    ensure (Predicate condition guard) = recordAssertion guard (Exact condition)

recordAssertion :: SBV.SBool -> Conclusion -> Proof ()
recordAssertion guard conclusion = Proof $ modify' $ \state ->
    let obligation = Obligation (proofInputs state) (proofPremises state) guard conclusion
    in state {proofObligations = obligation : proofObligations state}

checkProof :: Proof () -> IO [ProofResult]
checkProof (Proof program) = SBV.runSMTWith SBV.z3 $ do
    ((), state) <- runStateT program (ProofState [] (SBV.literal True) [] 0)
    SMT.query $ traverse checkObligation (reverse (proofObligations state))

checkObligation :: Obligation -> SMT.Query ProofResult
checkObligation (Obligation inputs premises guard conclusion) = do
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

checkConclusion :: [SBV.SBool] -> [(String, SBV.SInteger)] -> Conclusion -> SMT.Query ProofResult
checkConclusion context inputs conclusion = case conclusion of
    Exact condition -> do
        result <- checkNegation condition
        case result of
            SMT.Unsat -> pure Proved
            SMT.Sat -> counterexample
            _ -> pure Inconclusive
    Approximate sufficient necessary -> do
        result <- checkNegation sufficient
        case result of
            SMT.Unsat -> pure Proved
            _ -> do
                refutation <- checkNegation necessary
                case refutation of
                    SMT.Sat -> counterexample
                    _ -> pure Inconclusive
  where
    checkNegation condition = SMT.checkSatAssuming (SBV.sNot condition : context)
    counterexample = Refuted <$> traverse readInput (reverse inputs)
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
