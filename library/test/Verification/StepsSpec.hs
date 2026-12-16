module Verification.StepsSpec (testCases) where

import Prelude hiding ((==))
import qualified Prelude
import Primitives.AtomicBool (asPredicate, boolean)
import Primitives.IntToken
import Verification.Paths (checkTraces)
import Verification.Steps

testCases :: [(String, IO ())]
testCases =
    [ ("NEXTHOP is deferred, consumed once and preserves the caller", deferredHop)
    , ("all instructions count and exact-bound completion succeeds", instructionLimit)
    , ("a loop without shared accesses is bounded", pureLoop)
    ]

-- The first attempt schedules a retry, then still performs another shared access.
program :: [Step [String]]
program =
    [ Local (bind "outer" (VInt 7))
    , Call 4 [] (Just "answer")
    , Shared "outer" (\events frame -> (events ++ ["outer"], frame))
    , Return (\frame -> VInt (asInt (get "outer" frame) + asInt (get "answer" frame)))
    , Shared "attempt" (\events frame ->
        (events ++ ["attempt"], bind "again" (VBool (boolean (null events))) frame))
    , Branch 1 (asPredicate . asBool . get "again") 6 9
    , NextHop 4 []
    , Shared "after-hop" (\events frame -> (events ++ ["after-hop"], frame))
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
                    (updated, next) = access events
                walk updated next (positions ++ [position])
            Completed final
                | events Prelude.== ["attempt", "after-hop", "attempt", "outer"]
                , positions Prelude.== [(At 4, 2), (At 7, 2), (At 4, 2), (At 2, 1)]
                , cursor final Prelude.== Done
                , instructionsRun final Prelude.== 12
                , Just value <- result final -> pure [asInt value == 9]
                | otherwise -> error "Unexpected pc, stack, events or instruction count"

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

pureLoop :: IO ()
pureLoop = do
    (_, paths) <- checkTraces Nothing $ do
        _ <- advance 10 0 ([Goto 0] :: [Step ()]) (start 0 [])
        error "A nonterminating local loop must stop at the bound"
    if map snd paths Prelude.== [[StepLimitReached 10]]
        then pure () else fail (show paths)
