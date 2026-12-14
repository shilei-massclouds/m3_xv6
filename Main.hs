import Prelude hiding ((==), (>), (<=))
import Primitives.IntToken

main :: IO ()
main = do
    runProof $ do
        left <- input "left"
        right <- input "right"
        let total = left + right
        ensure (total == left + right)

        let (above, rest) = split (> 5) left
        ensure (above > 5)
        ensure (rest <= 5)
    putStrLn "All three assertions proved."
