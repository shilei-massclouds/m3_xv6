{-# LANGUAGE OverloadedRecordDot #-}

module ValueObjectSpec (main) where

import Prelude hiding ((==))
import qualified Prelude
import qualified Main as Generated
import Primitives.IntToken (ProofResult(..))
import Verification.Paths (checkTraces)

main :: IO ()
main = do
    (setup, paths) <- checkTraces Nothing (Generated.verificationWithLimit 256)
    if not (null paths)
        && all ((not . null) . snd) paths
        && all (all (Prelude.== Proved) . snd) paths
        && all (Prelude.== Proved) setup
        then pure ()
        else fail ("Value-object verification failed: " ++ show (setup, paths))
    case paths of
        (trace, results) : _ -> do
            (_, replayed) <- checkTraces (Just (words trace)) (Generated.verificationWithLimit 256)
            if replayed Prelude.== [(trace, results)]
                then pure ()
                else fail ("Value-object replay failed: " ++ show replayed)
        [] -> fail "Expected at least one value-object path"
