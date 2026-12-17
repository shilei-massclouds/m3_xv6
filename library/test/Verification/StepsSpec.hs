module Verification.StepsSpec (testCases) where

import Prelude hiding ((==), (/=))
import qualified Prelude
import Primitives.AtomicBool (AtomicBool, asPredicate, boolean)
import qualified Primitives.AtomicBool as Atomic
import Primitives.IntToken
import Verification.Control (current)
import Verification.Paths (checkTraces, onPath)
import Verification.Steps

testCases :: [(String, IO ())]
testCases =
    [ ("NEXTHOP is deferred, consumed once and preserves the caller", deferredHop)
    , ("atomic NEXTHOP suspends only when entered and returns to the caller", atomicHop)
    , ("all instructions count and exact-bound completion succeeds", instructionLimit)
    , ("method assertions stop and replay failures at the statement", methodAssertion)
    , ("a loop without shared accesses is bounded", pureLoop)
    , ("BusyCheck preserves pc and locals without consuming steps", waitingState)
    , ("symbolic swap_until explores completion and waiting", symbolicWait)
    ]

-- The first attempt schedules a retry, then still performs another shared access.
program :: [Step [String]]
program =
    [ Local (bind "outer" (VInt 7))
    , Call 4 [] (Just "answer")
    , Shared "outer" (\_ events frame -> (events ++ ["outer"], frame))
    , Return (\frame -> VInt (asInt (get "outer" frame) + asInt (get "answer" frame)))
    , Shared "attempt" (\_ events frame ->
        (events ++ ["attempt"], bind "again" (VBool (boolean (null events))) frame))
    , Branch 1 (asPredicate . asBool . get "again") 6 9
    , NextHop 4 []
    , Shared "after-hop" (\_ events frame -> (events ++ ["after-hop"], frame))
    , Return (const (VInt 2))
    , Return (const (VInt 2))
    ]

deferredHop :: IO ()
deferredHop = do
    (setup, paths) <- checkTraces Nothing (walk [] (start 0 []) [])
    if all (Prelude.== Proved) setup && map snd paths Prelude.== [[Proved]]
        then pure () else fail (show (setup, paths))
  where
    walk events machine positions = do
        progress <- advance 12 0 program machine
        case progress of
            Suspended _ paused access -> do
                let position = (cursor paused, length (frames paused))
                (updated, next, _) <- access current events
                walk updated next (positions ++ [position])
            Blocked _ -> error "NEXTHOP does not suspend the process"
            Completed final
                | events Prelude.== ["attempt", "after-hop", "attempt", "outer"]
                , positions Prelude.== [(At 4, 2), (At 7, 2), (At 4, 2), (At 2, 1)]
                , cursor final Prelude.== Done
                , instructionsRun final Prelude.== 12
                , Just value <- result final -> pure [asInt value == 9]
                | otherwise -> error "Unexpected pc, stack, events or instruction count"

atomicHop :: IO ()
atomicHop = do
    (_, paths) <- checkTraces Nothing $ do
        first <- advance 7 0 steps (start 0 [])
        case first of
            Suspended "before-hop" _ access -> do
                (afterFirst, resumed, _) <- access current 0
                next <- advance 7 0 steps resumed
                case next of
                    Suspended "atomic-hop" paused commit | cursor paused Prelude.== At 5 -> do
                        (updated, afterHop, _) <- commit current afterFirst
                        done <- advance 7 0 steps afterHop
                        case done of
                            Completed final | instructionsRun final Prelude.== 7, Just value <- result final ->
                                pure [updated == 3 .&&. asInt value == 3]
                            _ -> error "Atomic successor did not finish and resume its caller"
                    _ -> error "Atomic NEXTHOP must suspend at RETURN"
            _ -> error "Atomic NEXTHOP must not suspend before the rest of its method"
    if map snd paths Prelude.== [[Proved]] then pure () else fail (show paths)
  where
    steps =
        [ Call 3 [] (Just "answer")
        , Return (get "answer")
        , Goto 2
        , AtomicNextHop "atomic-hop" 6 [("amount", const (VInt 2))]
        , Shared "before-hop" (\_ counter frame -> (counter + 1, frame))
        , Return (const (VInt 0))
        , Shared "inside-hop" (\_ counter frame ->
            let updated = counter + asInt (get "amount" frame)
            in (updated, bind "updated" (VInt updated) frame))
        , Return (get "updated")
        ]

instructionLimit :: IO ()
instructionLimit = do
    (_, complete) <- checkTraces Nothing $ do
        (_, value) <- runProgram 12 program [] (start 0 [])
        pure [asInt value == 9]
    (_, limited) <- checkTraces Nothing $ do
        _ <- runProgram 11 program [] (start 0 [])
        error "Postconditions must not run on an unfinished path"
    if map snd complete Prelude.== [[Proved]] && map snd limited Prelude.== [[StepLimitReached 11]]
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

waitingProgram :: [Step AtomicBool]
waitingProgram =
    [ Local (bind "saved" (VInt 7))
    , SharedControl "attempt" 3 (\_ flag frame ->
        let (updated, effect) = Atomic.swapUntil flag (boolean True) (boolean False) current
        in (updated, frame, effect))
    , Return (get "saved")
    ]

waitingState :: IO ()
waitingState = do
    (setup, paths) <- checkTraces Nothing $ do
        initial <- onPath Atomic.newAtomicBool
        progress <- advance 20 0 waitingProgram (start 0 [])
        case progress of
            Suspended _ _ attempt -> do
                (locked, waiting, signal) <- attempt current (Atomic.store initial (boolean True))
                if cursor waiting Prelude.== At 1 && runState waiting Prelude.== BusyCheck
                    && instructionsRun waiting Prelude.== 2 && signal Prelude.== Quiet
                    then pure () else error "Failed swap must park at its own pc"
                paused <- advance 0 0 waitingProgram waiting
                case paused of
                    Blocked same | instructionsRun same Prelude.== 2 -> pure ()
                    _ -> error "Skipping BusyCheck must not consume any instructions"
                ready <- advance 20 0 waitingProgram (wake waiting)
                case ready of
                    Suspended _ _ retry -> do
                        (updated, resumed, _) <- retry current (Atomic.store locked (boolean False))
                        if cursor resumed Prelude.== At 2 && runState resumed Prelude.== Running
                            && instructionsRun resumed Prelude.== 3
                            then pure () else error "Successful swap must advance one instruction"
                        finished <- advance 20 0 waitingProgram resumed
                        case finished of
                            Completed final | Just value <- result final,
                                instructionsRun final Prelude.== 4 ->
                                    let (_, previous) = Atomic.swap updated (boolean False)
                                    in pure [asInt value == 7, previous == boolean True]
                            _ -> error "Waiting must preserve the outer local"
                    _ -> error "A woken process must retry its parked instruction"
            _ -> error "Expected an atomic scheduling point"
    if all (Prelude.== Proved) setup && map snd paths Prelude.== [[Proved, Proved]]
        then pure () else fail (show (setup, paths))

symbolicWait :: IO ()
symbolicWait = do
    (setup, paths) <- checkTraces Nothing $ do
        flag <- onPath Atomic.newAtomicBool
        value <- onPath newIntToken
        let initial = Atomic.store flag (Atomic.fromPredicate (value == 0))
        (_, returned) <- runProgram 4 waitingProgram initial (start 0 [])
        pure [asInt returned == 7 .&&. value /= 0]
    if all (Prelude.== Proved) setup && map snd paths Prelude.== [[Proved], [WaitingStalled]]
        then pure () else fail (show (setup, paths))
