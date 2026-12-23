{-# LANGUAGE OverloadedRecordDot #-}

module SpinLockSpec (main) where

import Prelude hiding ((==))
import qualified Prelude
import qualified Counter
import Data.List (isPrefixOf, isSuffixOf)
import qualified Main as Generated
import Primitives.AtomicBool (atomicBoolID)
import qualified Primitives.AtomicBool as Atomic
import Primitives.IntToken
import qualified SpinLock
import Verification.Paths (Paths, checkTraces, forPaths, onPath)
import qualified Verification.Steps as VM
import qualified Worker

main :: IO ()
main = do
    (setup, paths) <- checkTraces Nothing (Generated.verificationWithLimit 32)
    if not (null paths) && all ((Prelude.== [Proved]) . snd) paths && all (Prelude.== Proved) setup
        then pure () else fail ("All protected counter paths should complete and prove: " ++ show (setup, paths))
    (_, limited) <- checkTraces Nothing (Generated.verificationWithLimit 1)
    if map snd limited Prelude.== [[StepLimitReached 1]]
        then pure () else fail (show limited)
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
    runProof broadcastChecks
    stalledChecks
    putStrLn "Spinlock, global notification and waiting stall checks passed."

accessAt :: String -> String -> Int
accessAt file operation = case
    [position | (position, instruction) <- zip [0..] Counter.program,
        label <- case instruction of
            VM.Shared name _ -> [name]
            _ -> [],
        (file ++ ":") `isPrefixOf` label, (":" ++ operation) `isSuffixOf` label] of
    [position] -> position
    positions -> error ("Expected one access: " ++ show (file, operation, positions))

at :: Generated.ProcSlot -> Int -> Generated.Global -> Generated.Global
at slot position global =
    let proc = Generated.getProc slot global
    in Generated.setProc slot (proc {Worker.machine = VM.start position []}) global

lockedGlobal :: Proof Generated.Global
lockedGlobal = do
    global <- Generated.newGlobal
    let counter = global.counter
        lock = counter.lock
    pure (global {Generated.counter = counter
        {Counter.lock = lock {SpinLock.flag = Atomic.store lock.flag (Atomic.boolean True)},
         Counter.other = Atomic.store counter.other (Atomic.boolean True)}})

oneAccess :: Generated.ProcSlot -> Generated.Global -> Paths Generated.Global
oneAccess slot global = do
    (ready, pending) <- Generated.prepare 48 slot global
    case pending of
        [access] -> Generated.commit access ready
        _ -> error "Expected exactly one Running process access"

-- Drive a process from a held swap through its branch until it parks (BusyCheck).
park :: Generated.ProcSlot -> Generated.Global -> Paths Generated.Global
park slot global = do
    swapped <- oneAccess slot global
    (parked, remaining) <- Generated.prepare 48 slot swapped
    case remaining of
        [] -> pure parked
        _ -> error "Expected the process to park after a held swap"

broadcastChecks :: Proof ()
broadcastChecks = do
    initial <- lockedGlobal
    let acquirePC = accessAt "spinlock.spec" "swap"
        otherPC = accessAt "counter.spec" "swap"
        releasePC = accessAt "spinlock.spec" "store"
        prepared = at Generated.Worker0 acquirePC
            (at Generated.Worker1 otherPC (at Generated.Worker2 releasePC initial))
    forPaths (do
        first <- park Generated.Worker0 prepared
        second <- park Generated.Worker1 first
        if VM.runState second.worker0.machine Prelude.== VM.BusyCheck
            && VM.runState second.worker1.machine Prelude.== VM.BusyCheck
            then pure () else error "A held swap must park the process as BusyCheck"
        (skipped, pending) <- Generated.prepare 1 Generated.Worker0 second
        if null pending
            && VM.instructionsRun skipped.worker0.machine Prelude.== VM.instructionsRun second.worker0.machine
            && VM.runState skipped.worker0.machine Prelude.== VM.BusyCheck
            then pure () else error "A BusyCheck process must be skipped without spending steps"
        stored <- oneAccess Generated.Worker2 skipped
        notified <- oneAccess Generated.Worker2 stored
        if VM.runState notified.worker0.machine Prelude.== VM.Running
            && VM.runState notified.worker1.machine Prelude.== VM.Running
            && VM.cursor notified.worker0.machine Prelude.== VM.At acquirePC
            && VM.cursor notified.worker1.machine Prelude.== VM.At otherPC
            then pure () else error "Resume must wake every waiter, preserving their pcs"
        reparked <- park Generated.Worker1 notified
        if VM.runState reparked.worker1.machine Prelude.== VM.BusyCheck
            then pure () else error "An unrelated waiter must recheck and may wait again"
        acquired <- oneAccess Generated.Worker0 reparked
        if VM.runState acquired.worker0.machine Prelude.== VM.Running
            then pure () else error "The released lock should be acquired by the retry"
        pure acquired) $ \updated -> do
            let (_, previous) = Atomic.swap updated.counter.lock.flag (Atomic.boolean False)
            ensure (previous == Atomic.boolean True)
            ensure (atomicBoolID updated.counter.lock.flag == atomicBoolID initial.counter.lock.flag)
    -- Broadcast does not restart an already finished process.
    let finished = (VM.start 0 []) {VM.cursor = VM.Done, VM.frames = [], VM.result = Just VM.VUnit}
        proc = initial.worker1
        withFinished = initial {Generated.worker1 = proc {Worker.machine = finished}}
        awakened = Generated.wakeBusy withFinished
    if VM.cursor awakened.worker1.machine Prelude.== VM.Done
        && VM.instructionsRun awakened.worker1.machine Prelude.== 0
        then pure () else error "Broadcast must preserve finished processes"

stalledChecks :: IO ()
stalledChecks = do
    let waiters = do
            initial <- onPath lockedGlobal
            let prepared = at Generated.Worker0 (accessAt "spinlock.spec" "swap")
                    (at Generated.Worker1 (accessAt "counter.spec" "swap") initial)
            _ <- Generated.schedule [Generated.Worker0, Generated.Worker1] prepared
            error "Postconditions must not run when every unfinished process is BusyCheck"
    (setup, stalled) <- checkTraces Nothing waiters
    if all (Prelude.== Proved) setup && length stalled Prelude.== 2
        && all ((Prelude.== [WaitingStalled]) . snd) stalled
        then pure () else fail (show (setup, stalled))
    selected <- case stalled of
        (trace, _) : _ -> pure (words trace)
        [] -> fail "Expected a stalled trace to replay"
    (_, replayed) <- checkTraces (Just selected) waiters
    if replayed Prelude.== [(unwords selected, [WaitingStalled])]
        then pure () else fail (show replayed)
    (_, plainStore) <- checkTraces Nothing $ do
        initial <- onPath lockedGlobal
        let prepared = at Generated.Worker0 (accessAt "spinlock.spec" "swap")
                (at Generated.Worker2 (accessAt "counter.spec" "store") initial)
        waiting <- park Generated.Worker0 prepared
        stored <- oneAccess Generated.Worker2 waiting
        if VM.runState stored.worker0.machine Prelude.== VM.BusyCheck
            then pure () else error "Ordinary store must not notify waiters"
        _ <- Generated.schedule [Generated.Worker0, Generated.Worker2] stored
        error "A plain store cannot resume a BusyCheck process"
    if map snd plainStore Prelude.== [[WaitingStalled]]
        then pure () else fail (show plainStore)
