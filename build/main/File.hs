{-# LANGUAGE OverloadedRecordDot #-}

module File (File(..), newFile, write) where

import Prelude hiding (id)
import Primitives.ID (ID, newID)
import Primitives.IntToken (IntToken, Proof, newIntTokenInRange)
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

write :: (File, StringToken) -> (File, IntToken)
write (shared, _) = (shared, 0)
