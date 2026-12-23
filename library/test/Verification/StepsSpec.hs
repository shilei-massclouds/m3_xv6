module Verification.StepsSpec (testCases) where

import Prelude hiding ((==), (/=))
import qualified Prelude
import Primitives.AtomicBool (AtomicBool, asPredicate, boolean)
import qualified Primitives.AtomicBool as Atomic
import Primitives.IntToken
import Verification.Paths (checkTraces, onPath)
import Verification.Steps

testCases :: [(String, IO ())]
testCases =
    [ ("all instructions count and exact-bound completion succeeds", instructionLimit)
    , ("method assertions stop and replay failures at the statement", methodAssertion)
    , ("a loop without shared accesses is bounded", pureLoop)
    , ("BusyCheck preserves pc and locals without consuming steps", suspendState)
    , ("a symbolic spin loop explores completion and waiting", symbolicSuspend)
    ]

program :: [Step [String]]
program =
    [ Local (bind "outer" (VInt 7))
    , Call 4 [] (Just "answer")
    , Shared "outer" Quiet (\events frame -> (events ++ ["outer"], frame))
    , Return (\frame -> VInt (asInt (get "outer" frame) + asInt (get "answer" frame)))
    , Shared "attempt" Quiet (\events frame ->
        (events ++ ["attempt"], bind "again" (VBool (boolean (null events))) frame))
    , Branch 1 (asPredicate . asBool . get "again") 6 7
    , Return (const (VInt 2))
    , Return (const (VInt 2))
    ]

-- pc0: bind saved; pc1: swap True; pc2: IF old == True -> pc3 else pc4;
-- pc3: Suspend 1 (retry the swap); pc4: Return saved.
acquireProgram :: [Step AtomicBool]
acquireProgram =
    [ Local (bind "saved" (VInt 7))
    , Shared "swap" Quiet (\flag frame ->
        let (updated, previous) = Atomic.swap flag (boolean True)
        in (updated, bind "old" (VBool previous) frame))
    , Branch 1 (asPredicate . asBool . get "old") 3 4
    , Suspend 1
    , Return (get "saved")
    ]

instructionLimit :: IO ()
instructionLimit = do
    (_, complete) <- checkTraces Nothing $ do
        (_, value) <- runProgram 7 program [] (start 0 [])
        pure [asInt value == 9]
    (_, limited) <- checkTraces Nothing $ do
        _ <- runProgram 6 program [] (start 0 [])
        error "Postconditions must not run on an unfinished path"
    if map snd complete Prelude.== [[Proved]] && map snd limited Prelude.== [[StepLimitReached 6]]
        then pure () else fail (show (complete, limited))

methodAssertion :: IO ()
methodAssertion = do
    (_, paths) <- checkTraces Nothing verify
    case paths of
        [("assert:example.spec:3:pass", [Proved]), (trace, [Refuted _])]
            | trace Prelude.== "assert:example.spec:3:fail" -> do
                (_, replay) <- checkTraces (Just (words trace)) verify
                if replay Prelude.== [(trace, [Refuted [("value", 0)]])]
                    then pure () else fail (show replay)
        _ -> fail (show paths)
  where
    verify = do
        value <- onPath (input "value")
        let steps = [Assert "example.spec:3" (const (value /= 0)), Return (const VUnit)]
        _ <- runProgram 2 steps () (start 0 [])
        pure [value /= 0]

pureLoop :: IO ()
pureLoop = do
    (_, paths) <- checkTraces Nothing $ do
        _ <- advance 10 0 ([Goto 0] :: [Step ()]) (start 0 [])
        error "A nonterminating local loop must stop at the bound"
    if map snd paths Prelude.== [[StepLimitReached 10]]
        then pure () else fail (show paths)

suspendState :: IO ()
suspendState = do
    (setup, paths) <- checkTraces Nothing $ do
        initial <- onPath Atomic.newAtomicBool
        progress <- advance 20 0 acquireProgram (start 0 [])
        (locked, afterSwap, _) <- case progress of
            Suspended _ _ attempt -> attempt (Atomic.store initial (boolean True))
            _ -> error "Expected the swap scheduling point"
        waiting <- do
            parked <- advance 20 0 acquireProgram afterSwap
            case parked of
                Blocked machine -> pure machine
                _ -> error "A held flag must park the process"
        if cursor waiting Prelude.== At 1 && runState waiting Prelude.== BusyCheck
            && instructionsRun waiting Prelude.== 4
            then pure () else error "Suspend must park at the retry label as BusyCheck"
        ready <- advance 20 0 acquireProgram (wake waiting)
        (updated, afterRetry, _) <- case ready of
            Suspended _ _ retry -> retry (Atomic.store locked (boolean False))
            _ -> error "A woken process must retry its swap"
        finished <- advance 20 0 acquireProgram afterRetry
        case finished of
            Completed final | Just value <- result final,
                instructionsRun final Prelude.== 7 ->
                    let (_, previous) = Atomic.swap updated (boolean False)
                    in pure [asInt value == 7, previous == boolean True]
            _ -> error "Acquisition must complete after the retry"
    if all (Prelude.== Proved) setup && map snd paths Prelude.== [[Proved, Proved]]
        then pure () else fail (show (setup, paths))

symbolicSuspend :: IO ()
symbolicSuspend = do
    (setup, paths) <- checkTraces Nothing $ do
        flag <- onPath Atomic.newAtomicBool
        value <- onPath newIntToken
        let initial = Atomic.store flag (Atomic.fromPredicate (value == 0))
        (_, returned) <- runProgram 8 acquireProgram initial (start 0 [])
        pure [asInt returned == 7 .&&. value /= 0]
    if all (Prelude.== Proved) setup && map snd paths Prelude.== [[WaitingStalled], [Proved]]
        then pure () else fail (show (setup, paths))
