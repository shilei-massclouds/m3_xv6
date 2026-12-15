{-# LANGUAGE DuplicateRecordFields #-}
{-# LANGUAGE OverloadedRecordDot #-}

import Prelude hiding ((/=), (>=), id)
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
    initialOffset <- newIntToken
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

main :: IO ()
main = do
    runProof $ do
        global <- newGlobal
        ensure (global.file.content.len >= 0)
        ensure (global.proc0.id /= global.proc1.id)
    putStrLn "Global initialization checks passed."
