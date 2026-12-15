{-# LANGUAGE OverloadedRecordDot #-}

import Prelude hiding ((/=), id)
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

{-
data Proc = Proc {
    msg :: StringToken
}
-}

         {-
data Global = Global {
    file :: File,
    proc0 :: Proc,
    proc1 :: Proc
}

        -}

main :: IO ()
main = do
    runProof $ do
        first <- newFile
        second <- newFile
        ensure (first.id /= second.id)
    putStrLn "Distinct File IDs proved."
