import Prelude hiding ((==), (>), (<=))
import Primitives.IntToken

main :: IO ()
main = do
    runProof $ do
        left <- newIntToken
        right <- newIntToken
        let limit = 5 :: IntToken
            total = left + right
        ensure (total == left + right)

        let (above, rest) = split (> limit) left
        ensure (above > limit)
        ensure (rest <= limit)
    putStrLn "All three assertions proved."
