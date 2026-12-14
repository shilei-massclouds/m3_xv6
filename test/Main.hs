import Control.Monad (when)
import Data.SBV (SBool, Symbolic, (.&&), (.<=), (.==), (.>), (.>=))
import IntToken

main :: IO ()
main = do
    assertProved "identity, self-subtraction, and commutativity" $ do
        left <- input "left"
        right <- input "right"
        pure ((left .== left) .&& (left - left .== 0)
            .&& (left + right .== right + left))

    assertProved "singleton inputs sum to 3" $ do
        left <- input "left"
        right <- input "right"
        assume (left .== 1)
        assume (right .== 2)
        pure (left + right .== 3)

    assertProved "initial bounds imply a sum of at least 5" $ do
        left <- input "left"
        right <- input "right"
        assume (left .> 1)
        assume (right .> 2)
        pure (left + right .>= 5)

    assertProved "half-open integer ranges imply a sum of exactly 5" $ do
        left <- input "left"
        right <- input "right"
        assume ((left .> 1) .&& (left .<= 2))
        assume ((right .> 2) .&& (right .<= 3))
        pure (left + right .== 5)

    assertProved "remaining plus consumed equals the initial count" $ do
        initial <- input "initial"
        used <- input "used"
        pure (consume initial used + used .== initial)

    assertProved "bounded consumption leaves a nonnegative count" $
        remainingNonnegative True
    counterexample <- proveProperty (remainingNonnegative False)
    case counterexample of
        Refuted model -> putStrLn ("Expected counterexample:\n" ++ show model)
        _ -> fail ("expected a counterexample, got " ++ show counterexample)

    contradictory <- proveProperty $ do
        initial <- input "initial"
        assume (initial .== 0)
        assume (initial .> 0)
        pure (initial .== 0)
    case contradictory of
        InconsistentAssumptions -> putStrLn "Rejected inconsistent assumptions"
        _ -> fail ("expected inconsistent assumptions, got " ++ show contradictory)

assertProved :: String -> Symbolic SBool -> IO ()
assertProved label specification = do
    result <- proveProperty specification
    case result of
        Proved -> putStrLn ("Proved: " ++ label)
        _ -> fail (label ++ ": expected a proof, got " ++ show result)

consume :: IntToken -> IntToken -> IntToken
consume initial used = initial - used

remainingNonnegative :: Bool -> Symbolic SBool
remainingNonnegative enforceLimit = do
    initial <- input "initial"
    used <- input "used"
    assume (initial .>= 0)
    assume (used .>= 0)
    when enforceLimit (assume (used .<= initial))
    pure (consume initial used .>= 0)
