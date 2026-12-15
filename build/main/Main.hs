{-# LANGUAGE DuplicateRecordFields #-}
{-# LANGUAGE OverloadedRecordDot #-}

import Prelude hiding ((==), (>=), id)
import qualified Prelude
import Primitives.ID (ID, newID)
import Primitives.IntToken
import Primitives.StringToken (StringToken, newStringToken)

data File = File {
    id :: ID,
    content :: StringToken,
    offset :: IntToken
}

newFile :: Proof File
newFile = do
    identity <- newID
    initialContent <- newStringToken
    initialOffset <- newIntTokenInRange 0 (initialContent.len + 1)
    pure File {id = identity, content = initialContent, offset = initialOffset}

type Args = ()
type Shared = File

newtype Local = Local {msg :: StringToken}

data Cursor = At Int | Done deriving (Eq)

data CursorUpdate = Advance | Jump Int | Finish

type Step = (Args, Local, Shared) -> (Args, Local, Shared, CursorUpdate)

data Proc = Proc {
    id :: ID,
    steps :: [Step],
    cursor :: Cursor,
    args :: Args,
    props :: Local
}

newProc :: Proof Proc
newProc = do
    identity <- newID
    initialMsg <- newStringToken
    pure Proc {id = identity, steps = [writeMsg], cursor = At 0, args = (), props = Local initialMsg}

writeMsg :: Step
writeMsg (currentArgs, local, shared) =
    let (nextShared, _) = write (shared, local.msg)
    in (currentArgs, local, nextShared, Advance)

write :: (Shared, StringToken) -> (Shared, IntToken)
write (shared, _) = (shared, 0)

data Global = Global {
    id :: ID,
    file :: File,
    proc0 :: Proc,
    proc1 :: Proc
}

newGlobal :: Proof Global
newGlobal = do
    identity <- newID
    initialFile <- newFile
    firstProc <- newProc
    secondProc <- newProc
    pure Global {id = identity, file = initialFile, proc0 = firstProc, proc1 = secondProc}

data ProcSlot = Proc0 | Proc1 deriving (Show)

getProc :: ProcSlot -> Global -> Proc
getProc Proc0 global = global.proc0
getProc Proc1 global = global.proc1

setProc :: ProcSlot -> Proc -> Global -> Global
setProc Proc0 proc global = global {proc0 = proc}
setProc Proc1 proc global = global {proc1 = proc}

lookupStep :: Int -> Proc -> Maybe Step
lookupStep position proc = lookup position (zip [0..] proc.steps)

runStep :: ProcSlot -> Global -> Either String (Global, Maybe CursorUpdate)
runStep slot global =
    case current.cursor of
        Done -> Right (global, Nothing)
        At position -> case lookupStep position current of
            Nothing -> Left (show slot ++ ": no step at cursor " ++ show position)
            Just step ->
                let (nextArgs, nextProps, nextShared, cursorUpdate) =
                        step (current.args, current.props, global.file)
                    updated = current {args = nextArgs, props = nextProps}
                in Right (setProc slot updated (global {file = nextShared}), Just cursorUpdate)
  where
    current = getProc slot global

updateCursor :: ProcSlot -> CursorUpdate -> Global -> Either String Global
updateCursor slot cursorUpdate global =
    case current.cursor of
        Done -> Right global
        At position -> case cursorUpdate of
            Advance -> case lookupStep (position + 1) current of
                Nothing -> move Done
                Just _ -> move (At (position + 1))
            Jump target -> case lookupStep target current of
                Nothing -> Left (show slot ++ ": invalid jump target " ++ show target)
                Just _ -> move (At target)
            Finish -> move Done
  where
    current = getProc slot global
    move next = Right (setProc slot (current {cursor = next}) global)

schedule :: Global -> Either String Global
schedule global
    | global.proc0.cursor Prelude.== Done && global.proc1.cursor Prelude.== Done = Right global
    | otherwise = do
        next <- runTurn Proc0 global
        runTurn Proc1 next >>= schedule
  where
    runTurn slot current = do
        (updated, cursorUpdate) <- runStep slot current
        case cursorUpdate of
            Nothing -> Right updated
            Just instruction -> updateCursor slot instruction updated

main :: IO ()
main = do
    runProof $ do
        global0 <- newGlobal

        let old_content = global0.file.content
        let old_offset = global0.file.offset
        let msg0 = global0.proc0.props.msg
        let msg1 = global0.proc1.props.msg
        let global1 = either error Prelude.id (schedule global0)

        ensure (old_content.len >= 0)
        ensure (old_content.len >= old_offset .&&. old_offset >= 0)
        if global1.proc0.cursor Prelude.== Done && global1.proc1.cursor Prelude.== Done
            then pure ()
            else error "Schedule did not finish both processes."
        ensure (global1.id == global0.id .&&. global1.file.id == global0.file.id)
        ensure (global1.proc0.id == global0.proc0.id .&&. global1.proc1.id == global0.proc1.id)
        ensure (global1.file.content == old_content .&&. global1.file.offset == old_offset)
        ensure (global1.proc0.props.msg == msg0 .&&. global1.proc1.props.msg == msg1)
    putStrLn "Schedule checks passed."
