import Prelude hiding ((==), (>), (<=))
import Primitives.IntToken

main :: IO ()
main = do
    runProof $ do
        a <- newIntToken
        b <- newIntToken
        let c = a + b
        ensure (c == a + b)

        let limit = 5
        let (matched, unmatched) = split (> limit) a
        ensure (matched > limit)
        ensure (unmatched <= limit)
    putStrLn "All three assertions proved."
