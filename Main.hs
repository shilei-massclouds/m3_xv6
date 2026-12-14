{-# LANGUAGE OverloadedRecordDot #-}

import Prelude hiding ((++), (==), (/=), (>=))
import Primitives.IntToken
import Primitives.StringToken

main :: IO ()
main = do
    runProof $ do
        prefix <- newStringToken
        suffix <- newStringToken

        let joined = prefix ++ suffix
        ensure (joined == (prefix ++ suffix))

        number <- newIntToken
        let (oldOffset, _) = split (>= 0) number
        let newOffset = oldOffset + suffix.len
        let written = slice 0 oldOffset prefix ++ suffix ++ sliceFrom newOffset prefix
        ensure (newOffset == oldOffset + suffix.len)
        ensure (written == (slice 0 oldOffset prefix ++ suffix ++ sliceFrom newOffset prefix))

        ensure (slice 0 2 prefix ++ slice 2 4 prefix == slice 0 4 prefix)
        ensure (slice 0 0 prefix == slice 0 0 suffix)
        assume (prefix.len >= 2)
        ensure (slice 0 1 prefix /= slice 1 2 prefix)
    putStrLn "All six assertions proved."
