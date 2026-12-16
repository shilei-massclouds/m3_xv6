module AtomicCallsSpec (main) where

import Data.List (isPrefixOf, sort)
import qualified Main as Generated
import Primitives.IntToken (ProofResult(..))
import Verification.Paths (checkTraces)

main :: IO ()
main = do
    (setup, paths) <- checkTraces Nothing Generated.verification
    let calls trace = filter (isPrefixOf "Worker") (words trace)
        worker0 = "Worker0:worker.spec:4:atomic-increment"
        worker1 = "Worker1:worker.spec:4:atomic-increment"
        orders = sort (map (calls . fst) paths)
        expected = replicate 3 [worker0, worker1] ++ replicate 3 [worker1, worker0]
    if all (== Proved) setup && all ((== [Proved]) . snd) paths && orders == expected
        then pure () else fail (show (setup, paths))
    case paths of
        (trace, _) : _ -> do
            (_, replay) <- checkTraces (Just (words trace)) Generated.verification
            if replay == [(trace, [Proved])] then pure () else fail (show replay)
        [] -> fail "Expected atomic call paths"
    putStrLn "Atomic calls preserve symbolic branches and replay without interleaving internal accesses."
