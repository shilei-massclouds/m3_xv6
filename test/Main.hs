import IntToken

main = do
{-
    let a = IntToken (x == 1)
    let b = IntToken (x == 1)

    let c = a + b
-}
    let c = IntToken (== 1) "1"
    print c
