module AtomicCallsSpec (main) where

import Data.List (isPrefixOf)
import qualified Main as Generated
import Primitives.IntToken (ProofResult(..))
import Verification.Paths (checkTraces)

main :: IO ()
main = do
    (setup, paths) <- checkTraces Nothing Generated.verification
    let increment slot = slot ++ ":worker.spec:4:atomic-increment"
        observe slot = slot ++ ":counter.spec:13:read-value"
        accesses slot = [increment slot, observe slot]
        workerAccesses slot trace = filter (isPrefixOf (slot ++ ":")) (words trace)
        correctAccesses trace = all (\slot -> workerAccesses slot trace == accesses slot) ["Worker0", "Worker1"]
        orders = map (filter (isPrefixOf "Worker") . words . fst) paths
        (increment0, increment1) = (increment "Worker0", increment "Worker1")
        (observe0, observe1) = (observe "Worker0", observe "Worker1")
        interleaved = [[increment0, increment1, observe0, observe1], [increment1, increment0, observe1, observe0]]
    if all (== Proved) setup && all ((== [Proved]) . snd) paths
        && all (correctAccesses . fst) paths && all (`elem` orders) interleaved
        then pure () else fail (show (setup, paths))
    case paths of
        (trace, _) : _ -> do
            (_, replay) <- checkTraces (Just (words trace)) Generated.verification
            if replay == [(trace, [Proved])] then pure () else fail (show replay)
        [] -> fail "Expected atomic call paths"
    putStrLn "Registered calls hide internal accesses; unregistered methods still interleave."
