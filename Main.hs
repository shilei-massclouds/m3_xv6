import Prelude hiding ((++), (==), (>=))
import Primitives.IntToken
import Primitives.StringToken

main :: IO ()
main = do
    runProof $ do
        original <- newStringToken
        bytes <- newStringToken

        let joined = original ++ bytes
        ensure (sameString joined (original ++ bytes))

        number <- newIntToken
        let (oldOffset, _) = split (>= 0) number
            newOffset = oldOffset + stringLength bytes
            written = slice 0 oldOffset original ++ bytes ++ sliceFrom newOffset original
        ensure (newOffset == oldOffset + stringLength bytes)
        ensure (sameString written
            (slice 0 oldOffset original ++ bytes ++ sliceFrom newOffset original))
    putStrLn "All three assertions proved."
