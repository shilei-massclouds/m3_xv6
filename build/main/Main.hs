{-# LANGUAGE DuplicateRecordFields #-}
{-# LANGUAGE OverloadedRecordDot #-}

import Prelude hiding ((++), (==), (>=), id)
import Primitives.ID (ID, newID)
import Primitives.IntToken
import Primitives.StringToken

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

data Proc = Proc {
    id :: ID,
    msg :: StringToken
}

newProc :: Proof Proc
newProc = do
    identity <- newID
    initialMsg <- newStringToken
    pure Proc {id = identity, msg = initialMsg}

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

write :: (Global, StringToken) -> (Global, IntToken)
write (global, bytes) =
    let originalFile = global.file
        originalContent = originalFile.content
        originalOffset = originalFile.offset
        bytesWritten = bytes.len
        nextOffset = originalOffset + bytesWritten
        nextContent = slice 0 originalOffset originalContent ++ bytes ++ sliceFrom nextOffset originalContent
        updatedFile = originalFile {content = nextContent, offset = nextOffset}
    in (global {file = updatedFile}, bytesWritten)

main :: IO ()
main = do
    runProof $ do
        global <- newGlobal

        let old_content = global.file.content
        let old_offset = global.file.offset
        let message = global.proc0.msg
        let (global1, written) = write (global, message)
        let (emptyMessage, _) = refineBy (\bytes -> bytes.len == 0) message
        let (unchanged, emptyWritten) = write (global, emptyMessage)

        ensure (old_content.len >= 0)
        ensure (old_content.len >= old_offset .&&. old_offset >= 0)
        ensure (global1.id == global.id .&&. global1.file.id == global.file.id)
        ensure (written == message.len)
        ensure (global1.file.offset == old_offset + written)
        ensure (global1.file.content.len >= global1.file.offset .&&. global1.file.offset >= 0)
        ensure (slice old_offset global1.file.offset global1.file.content == message)
        ensure (emptyWritten == 0)
        ensure (unchanged.file.content == old_content .&&. unchanged.file.offset == old_offset)
    putStrLn "Global initialization and write checks passed."
