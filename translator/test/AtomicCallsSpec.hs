module AtomicCallsSpec (main) where

import Data.List (isPrefixOf, sort)
import qualified Main as Generated
import Primitives.IntToken (ProofResult(..))
import Verification.Paths (checkTraces, onPath, traceTasks)
import qualified Verification.Steps as VM

main :: IO ()
main = do
    (setup, paths) <- checkTraces Nothing Generated.verification
    let workerPaths = [(trace, results) | (trace, results) <- paths, "scenario:workers " `isPrefixOf` trace]
        mixedPaths = [(trace, results) | (trace, results) <- paths, "scenario:worker_observer " `isPrefixOf` trace]
        increment slot = slot ++ ":worker.spec:4:atomic-increment"
        observe slot = slot ++ ":counter.spec:13:read-value"
        accesses slot = [increment slot, observe slot]
        workerAccesses slot trace = filter (isPrefixOf (slot ++ ":")) (words trace)
        correctAccesses trace = all (\slot -> workerAccesses slot trace == accesses slot) ["worker0", "worker1"]
        orders = map (filter (isPrefixOf "worker") . words . fst) workerPaths
        (increment0, increment1) = (increment "worker0", increment "worker1")
        (observe0, observe1) = (observe "worker0", observe "worker1")
        interleaved = [[increment0, increment1, observe0, observe1], [increment1, increment0, observe1, observe0]]
    if all (== Proved) setup && not (null workerPaths) && not (null mixedPaths)
        && length paths == length workerPaths + length mixedPaths
        && all ((== [Proved]) . snd) workerPaths && all ((== replicate 3 Proved) . snd) mixedPaths
        && all (correctAccesses . fst) workerPaths && all (`elem` orders) interleaved
        then pure () else fail (show (setup, paths))
    mapM_ (\(trace, expected) -> do
        (_, replay) <- checkTraces (Just (words trace)) Generated.verification
        if replay == [(trace, expected)] then pure () else fail (show replay))
        (take 1 workerPaths ++ take 1 mixedPaths)
    planned <- traceTasks Generated.verification
    workers <- traceTasks (onPath Generated.newGlobal >>= Generated.scenario_workers VM.defaultMaxSteps)
    mixed <- traceTasks (onPath Generated.newGlobal >>= Generated.scenario_worker_observer VM.defaultMaxSteps)
    let independent = map ("scenario:workers " ++) workers ++ map ("scenario:worker_observer " ++) mixed
    if sort planned == sort independent && sort planned == sort (map fst paths)
        then pure () else fail "Scenarios must enumerate independently from the same initial global."
    putStrLn "Registered calls hide internal accesses; unregistered methods still interleave."
