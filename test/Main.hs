import IntToken

main = do
    let a = IntToken (== 1) "1"
    let b = IntToken (== 1) "1"
    let c = a + b
    print c
