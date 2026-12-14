module IntToken (IntToken, ProofResult(..), assume, input, proveProperty) where

import Data.SBV (SBool, SInteger, SMTResult(..), SatResult(..), Symbolic,
                 constrain, runSMTWith, sInteger, sNot, z3)
import Data.SBV.Control (CheckSatResult(..), checkSat, getSMTResult, query)

type IntToken = SInteger

data ProofResult
    = Proved
    | Refuted SatResult
    | InconsistentAssumptions
    | Inconclusive
    deriving (Show)

input :: String -> Symbolic IntToken
input = sInteger

assume :: SBool -> Symbolic ()
assume = constrain

proveProperty :: Symbolic SBool -> IO ProofResult
proveProperty specification = runSMTWith z3 $ do
    property <- specification
    query $ do
        premises <- checkSat
        case premises of
            Unsat -> pure InconsistentAssumptions
            Sat -> do
                constrain (sNot property)
                result <- getSMTResult
                pure $ case result of
                    Unsatisfiable{} -> Proved
                    Satisfiable{} -> Refuted (SatResult result)
                    _ -> Inconclusive
            _ -> pure Inconclusive
