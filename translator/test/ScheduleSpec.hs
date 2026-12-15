{-# LANGUAGE OverloadedRecordDot #-}

module ScheduleSpec (main) where

import Prelude hiding ((==))
import qualified Mailbox
import qualified Main as Generated
import Primitives.IntToken (ensure, runProof, (==))
import qualified Worker

main :: IO ()
main = do
    Generated.main
    runProof $ do
        initial <- Generated.newGlobal
        onlyFirst <- either error pure (Generated.schedule [Generated.Worker0] initial)
        case (onlyFirst.worker0.cursor, onlyFirst.worker1.cursor) of
            (Worker.Done, Worker.At 0) -> pure ()
            _ -> error "Scheduling Worker0 should finish it without advancing Worker1."
        both <- either error pure (Generated.schedule [Generated.Worker0, Generated.Worker1] initial)
        case (both.worker0.cursor, both.worker1.cursor) of
            (Worker.Done, Worker.Done) -> pure ()
            _ -> error "Scheduling both workers should finish both."
        ensure (both.id == initial.id)
        ensure (both.mailbox.id == initial.mailbox.id)
        ensure (both.worker0.id == initial.worker0.id)
        ensure (both.worker1.id == initial.worker1.id)
        ensure (both.worker0.props.payload == initial.worker0.props.payload)
        ensure (both.worker1.props.payload == initial.worker1.props.payload)
    putStrLn "Schedule checks passed."
