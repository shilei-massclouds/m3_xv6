module Verification.Steps
    ( Steps, Progress(..), nextStep, readShared, writeShared, branchStep, runSteps
    ) where

import Primitives.IntToken (Predicate)
import Verification.Paths (Paths, branch)

newtype Steps shared result = Steps {nextStep :: Paths (Progress shared result)}

data Progress shared result
    = Returned result
    | SharedAccess String (shared -> (shared, Steps shared result))

instance Functor (Steps shared) where
    fmap transform steps = steps >>= pure . transform

instance Applicative (Steps shared) where
    pure = Steps . pure . Returned
    functions <*> values = functions >>= (`fmap` values)

instance Monad (Steps shared) where
    steps >>= continue = Steps $ do
        progress <- nextStep steps
        case progress of
            Returned result -> nextStep (continue result)
            SharedAccess label access -> pure $ SharedAccess label $ \shared ->
                let (updated, rest) = access shared in (updated, rest >>= continue)

readShared :: String -> (shared -> value) -> Steps shared value
readShared label get = Steps $ pure $ SharedAccess label $ \shared -> (shared, pure (get shared))

writeShared :: String -> (shared -> shared) -> Steps shared ()
writeShared label update = Steps $ pure $ SharedAccess label $ \shared -> (update shared, pure ())

branchStep :: Int -> Predicate -> Steps shared result -> Steps shared result -> Steps shared result
branchStep point condition yes no = Steps (branch point condition (nextStep yes) (nextStep no))

runSteps :: shared -> Steps shared result -> Paths (shared, result)
runSteps shared steps = do
    progress <- nextStep steps
    case progress of
        Returned result -> pure (shared, result)
        SharedAccess _ access -> let (updated, rest) = access shared in runSteps updated rest
