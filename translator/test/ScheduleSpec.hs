{-# LANGUAGE OverloadedRecordDot #-}

module ScheduleSpec (main) where

import Prelude hiding ((==), (<), (>=))
import Data.List (isInfixOf)
import qualified Mailbox
import qualified Main as Generated
import Primitives.IntToken (IntToken, ProofResult(..), checkProof, ensure, newIntToken, refineBy, runProof, (==), (<), (>=))
import Verification.Paths (branch, checkTraces, forPaths, forSelectedPath, guardAssertion)
import qualified Worker

main :: IO ()
main = do
    (_, paths) <- checkTraces Nothing Generated.verification
    let outcomes = [outcome | (_, [Proved, outcome, Proved]) <- paths]
    if length outcomes /= length paths
        then fail "Entry calls must preserve the returned value and updated receiver, and disabled assertions must pass."
        else pure ()
    case ([() | Proved <- outcomes], [() | Refuted _ <- outcomes]) of
        (_ : _, _ : _) -> pure ()
        _ -> fail "The unlocked Mailbox should refute some paths only for the enabled assertion."
    if any (isInfixOf "worker.spec:" . fst) paths
        then fail "Writing a private property must not create a shared scheduling point."
        else pure ()
    runProof $ do
        initial <- Generated.newGlobal
        forPaths (Generated.schedule [Generated.Worker0] initial) $ \onlyFirst ->
            case (onlyFirst.worker0.cursor, onlyFirst.worker1.cursor) of
                (Worker.Done, Worker.At 0) -> do
                    ensure (onlyFirst.worker0.locals.ret == initial.worker0.locals.ret + initial.worker0.locals.payload.len + 1)
                    ensure (onlyFirst.worker1.locals.ret == initial.worker1.locals.ret)
                _ -> error "Scheduling Worker0 should finish it without advancing Worker1."
        forPaths (Generated.schedule [Generated.Worker0, Generated.Worker1] initial) $ \both -> do
            case (both.worker0.cursor, both.worker1.cursor) of
                (Worker.Done, Worker.Done) -> pure ()
                _ -> error "Scheduling both workers should finish both."
            ensure (both.id == initial.id)
            ensure (both.mailbox.id == initial.mailbox.id)
            ensure (both.worker0.id == initial.worker0.id)
            ensure (both.worker1.id == initial.worker1.id)
            ensure (both.worker0.locals.payload == initial.worker0.locals.payload)
            ensure (both.worker1.locals.payload == initial.worker1.locals.payload)
            ensure (both.worker0.locals.ret == initial.worker0.locals.ret + initial.worker0.locals.payload.len + 1)
            ensure (both.worker1.locals.ret == initial.worker1.locals.ret + initial.worker1.locals.payload.len + 1)
    branchChecks
    conditionalChecks
    putStrLn "Schedule checks passed."

branchChecks :: IO ()
branchChecks = do
    alternatives <- checkProof $ do
        argument <- newIntToken
        forPaths (branch 1 (argument == 0) (pure 0) (pure 1)) $ \result ->
            ensure ((result :: IntToken) == 0)
    case alternatives of
        [Proved, Proved, Refuted _] -> pure ()
        _ -> fail ("Expected both reachable branches to be checked: " ++ show alternatives)
    runProof $ forPaths (branch 1 ((0 :: IntToken) == 0) (pure 0) (pure 1)) $ \result ->
        ensure ((result :: IntToken) == 0)
    runProof $ do
        argument <- newIntToken
        forSelectedPath [(1, 2)] (branch 1 (argument == 0) (pure 0) (pure 1)) $ \result ->
            ensure ((result :: IntToken) == 1)
    unavailable <- checkProof $ do
        argument <- newIntToken
        let (nonnegative, _) = refineBy (>= 0) argument
        forPaths (branch 1 (nonnegative == 0) (pure ()) (pure ())) pure
    case unavailable of
        [Refuted _] -> pure ()
        _ -> fail ("Expected an undefined IF condition to fail: " ++ show unavailable)

conditionalChecks :: IO ()
conditionalChecks = do
    results <- checkProof $ do
        argument <- newIntToken
        let (nonnegative, _) = refineBy (>= 0) argument
        ensure (guardAssertion (argument >= 0) (nonnegative >= 0))
        ensure (guardAssertion (argument < 0) (nonnegative >= 0))
    case results of
        [Proved, Refuted _] -> pure ()
        _ -> fail ("A conditional assertion should require a defined assertion only when enabled: " ++ show results)
