{-# LANGUAGE OverloadedRecordDot #-}

module SpinLockSpec (main) where

import Prelude hiding ((==))
import qualified Prelude
import qualified Counter
import qualified Main as Generated
import Primitives.AtomicBool (atomicBoolID)
import Primitives.IntToken
import qualified SpinLock
import Verification.Paths (checkTraces, forPaths, onPath)

main :: IO ()
main = do
    (setup, paths) <- checkTraces Nothing (Generated.verificationWithLimit 32)
    let complete = [trace | (trace, [Proved]) <- paths]
        incomplete = [trace | (trace, [StepLimitReached 32]) <- paths]
        unexpected = [(trace, results) | (trace, results) <- paths,
            results Prelude./= [Proved], results Prelude./= [StepLimitReached 32]]
    if not (null complete) && not (null incomplete) && null unexpected && all (Prelude.== Proved) setup
        then pure () else fail (show (setup, length complete, length incomplete, unexpected))
    runProof $ do
        initial <- Counter.newCounter
        forPaths (Counter.outer initial) $ \(updated, answer) -> do
            ensure (answer == 7)
            ensure (updated.value == 2)
            ensure (updated.id == initial.id)
            ensure (updated.lock.id == initial.lock.id)
            ensure (atomicBoolID updated.lock.flag == atomicBoolID initial.lock.flag)
    (_, looping) <- checkTraces Nothing $ do
        initial <- onPath Counter.newCounter
        _ <- Counter.spin initial
        error "The generated local-only retry must stop at the instruction limit"
    if map snd looping Prelude.== [[StepLimitReached 48]]
        then pure () else fail (show looping)
    putStrLn "Spinlock mutual exclusion, incomplete paths and deferred NEXTHOP checks passed."
