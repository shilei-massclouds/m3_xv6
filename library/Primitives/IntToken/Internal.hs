{-# LANGUAGE GeneralizedNewtypeDeriving #-}

module Primitives.IntToken.Internal where

import Prelude hiding ((==), (/=), (<), (<=), (>), (>=))
import qualified Prelude
import Control.Monad.Trans.Class (lift)
import Control.Monad.Trans.State.Strict (StateT, modify', runStateT)
import qualified Control.Monad.Trans.State.Strict as State
import Data.Maybe (catMaybes)
import qualified Data.SBV as SBV
import qualified Data.SBV.Control as SMT
import Primitives.ID.Internal (ID(..))

data IntToken = IntToken SBV.SInteger SBV.SBool (Maybe ID)

intTokenID :: IntToken -> Maybe ID
intTokenID (IntToken _ _ identity) = identity

-- A value with an unsatisfiable guard: any assertion involving it becomes
-- unreachable. Used as the result of a sum-type accessor on the wrong variant.
falseIntToken :: IntToken
falseIntToken = IntToken (SBV.literal 0) (SBV.literal False) Nothing

data Predicate = Predicate SBV.SBool SBV.SBool

negatePredicate :: Predicate -> Predicate
negatePredicate (Predicate condition guard) = Predicate (SBV.sNot condition) guard

infixr 3 .&&.
infixr 2 .||.

(.&&.) :: Predicate -> Predicate -> Predicate
Predicate left leftGuard .&&. Predicate right rightGuard =
    Predicate (left SBV..&& right) (leftGuard SBV..&& rightGuard)

(.||.) :: Predicate -> Predicate -> Predicate
Predicate left leftGuard .||. Predicate right rightGuard =
    Predicate (left SBV..|| right) (leftGuard SBV..&& rightGuard)

instance Num IntToken where
    (+) = combine (+)
    (-) = combine (-)
    (*) = combine (*)
    negate = transform negate
    abs = transform abs
    signum = transform signum
    fromInteger value = IntToken (SBV.literal value) (SBV.literal True) Nothing

combine :: (SBV.SInteger -> SBV.SInteger -> SBV.SInteger) -> IntToken -> IntToken -> IntToken
combine operation (IntToken left leftGuard _) (IntToken right rightGuard _) =
    IntToken (operation left right) (leftGuard SBV..&& rightGuard) Nothing

transform :: (SBV.SInteger -> SBV.SInteger) -> IntToken -> IntToken
transform operation (IntToken value guard _) = IntToken (operation value) guard Nothing

comparison :: (SBV.SInteger -> SBV.SInteger -> SBV.SBool) -> IntToken -> IntToken -> Predicate
comparison operation (IntToken left leftGuard _) (IntToken right rightGuard _) =
    Predicate (operation left right) (leftGuard SBV..&& rightGuard)

infix 4 ==, /=, <, <=, >, >=

class TokenEquality token where
    (==), (/=) :: token -> token -> Predicate
    left /= right = case left == right of
        Predicate condition guard -> Predicate (SBV.sNot condition) guard

instance TokenEquality IntToken where
    (==) = comparison (SBV..==)

instance TokenEquality ID where
    left == right = Predicate (SBV.literal (left Prelude.== right)) (SBV.literal True)

(<), (<=), (>), (>=) :: IntToken -> IntToken -> Predicate
(<)  = comparison (SBV..<)
(<=) = comparison (SBV..<=)
(>)  = comparison (SBV..>)
(>=) = comparison (SBV..>=)

class TokenRefinement token where
    refineBy :: (token -> Predicate) -> token -> (token, token)

instance TokenRefinement IntToken where
    refineBy matches token@(IntToken value tokenGuard identity) =
        let (matched, unmatched) = refinementGuards tokenGuard (matches token)
        in (IntToken value matched identity, IntToken value unmatched identity)

selectInt :: Predicate -> IntToken -> IntToken -> IntToken
selectInt (Predicate condition conditionGuard) (IntToken left leftGuard _) (IntToken right rightGuard _) =
    IntToken (SBV.ite condition left right)
             (conditionGuard SBV..&& (condition SBV..=> leftGuard) SBV..&& (SBV.sNot condition SBV..=> rightGuard))
             Nothing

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
    | StepLimitReached Int
    | WaitingStalled
    deriving (Eq, Show)

newtype Proof result = Proof (StateT ProofState SBV.Symbolic result)
    deriving (Functor, Applicative, Monad)

data ProofState = ProofState
    { proofInputs :: [(String, SBV.SInteger)]
    , proofPremises :: SBV.SBool
    , proofPath :: SBV.SBool
    , proofObligations :: [Obligation]
    , proofLabel :: Maybe String
    , proofNextID :: !Integer
    }

data Obligation
    = Obligation [(String, SBV.SInteger)] SBV.SBool SBV.SBool Predicate (Maybe String)
    | StoppedObligation SBV.SBool SBV.SBool String ProofResult

recordStopped :: String -> ProofResult -> Proof ()
recordStopped label result = Proof $ modify' $ \state -> state
    {proofObligations = StoppedObligation (proofPremises state) (proofPath state) label result
        : proofObligations state}

newID :: Proof ID
newID = Proof $ State.state $ \proofState ->
    let next = proofNextID proofState
    in (ID next, proofState {proofNextID = next + 1})

newIntToken :: Proof IntToken
newIntToken = input "unnamed"

newIntTokenAtLeast :: IntToken -> Proof IntToken
newIntTokenAtLeast lower = do
    value <- newIntToken
    assume (value >= lower)
    pure value

newIntTokenInRange :: IntToken -> IntToken -> Proof IntToken
newIntTokenInRange lower upper = do
    let Predicate ordered boundsGuard = lower < upper
    ensure (Predicate (boundsGuard SBV..&& ordered) (SBV.literal True))
    value <- newIntToken
    assume (value >= lower .&&. value < upper)
    pure value

input :: String -> Proof IntToken
input label = do
    identity <- newID
    symbolicInt (Just identity) label

symbolicInt :: Maybe ID -> String -> Proof IntToken
symbolicInt identity label = Proof $ do
    value <- lift SBV.sInteger_
    modify' $ \state -> state {proofInputs = (label, value) : proofInputs state}
    pure (IntToken value (SBV.literal True) identity)

assume :: Predicate -> Proof ()
assume (Predicate condition guard) = Proof $ modify' $ \state ->
    state {proofPremises = proofPremises state SBV..&& guard SBV..&& condition}

underPath :: SBV.SBool -> Proof () -> Proof ()
underPath condition action = do
    parent <- Proof State.get
    Proof $ modify' $ \state -> state {proofPath = proofPath parent SBV..&& condition}
    action
    Proof $ modify' $ \state -> state
        { proofInputs = proofInputs parent
        , proofPremises = proofPremises parent
        , proofPath = proofPath parent
        }

withProofLabel :: String -> Proof () -> Proof ()
withProofLabel label action = do
    parentLabel <- Proof (State.gets proofLabel)
    Proof $ modify' $ \state -> state {proofLabel = Just label}
    action
    Proof $ modify' $ \state -> state {proofLabel = parentLabel}

class Assertion condition where
    ensure :: condition -> Proof ()

instance Assertion Predicate where
    ensure predicate = Proof $ modify' $ \state ->
        let obligation = Obligation (proofInputs state) (proofPremises state) (proofPath state) predicate (proofLabel state)
        in state {proofObligations = obligation : proofObligations state}

checkProof :: Proof () -> IO [ProofResult]
checkProof program = map snd <$> checkLabeledProof program

checkLabeledProof :: Proof () -> IO [(Maybe String, ProofResult)]
checkLabeledProof (Proof program) = SBV.runSMTWith SBV.z3 $ do
    ((), state) <- runStateT program (ProofState [] (SBV.literal True) (SBV.literal True) [] Nothing 0)
    SMT.query $ catMaybes <$> traverse checkLabeled (reverse (proofObligations state))
  where
    checkLabeled obligation = fmap ((,) (label obligation)) <$> checkObligation obligation
    label (Obligation _ _ _ _ name) = name
    label (StoppedObligation _ _ name _) = Just name

checkObligation :: Obligation -> SMT.Query (Maybe ProofResult)
checkObligation (StoppedObligation premises path _ result) = do
    status <- SMT.checkSatAssuming [premises, path]
    pure $ case status of
        SMT.Unsat -> Nothing
        SMT.Sat -> Just result
        _ -> Just Inconclusive
checkObligation (Obligation inputs premises path (Predicate conclusion guard) _) = do
    premiseStatus <- SMT.checkSatAssuming [premises]
    case premiseStatus of
        SMT.Unsat -> pure (Just InconsistentAssumptions)
        SMT.Sat -> do
            pathStatus <- if SBV.unliteral path Prelude.== Just True
                then pure SMT.Sat else SMT.checkSatAssuming context
            case pathStatus of
                SMT.Unsat -> pure Nothing
                SMT.Sat -> Just <$> checkGuarded
                _ -> pure (Just Inconclusive)
        _ -> pure (Just Inconclusive)
  where
    context = [premises, path]
    checkGuarded = do
        status <- SMT.checkSatAssuming (guard : context)
        case status of
            SMT.Unsat -> pure Unreachable
            SMT.Sat -> checkConclusion (guard : context) inputs conclusion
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
