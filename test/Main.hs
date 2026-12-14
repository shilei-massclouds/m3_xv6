import IntToken

main :: IO ()
main = do
    test1
    test2
    test3

test1 :: IO ()
test1 = do
    let a = IntToken (== 1) "1"
    let b = IntToken (== 2) "2"
    let c = a + b
    print c

test2 :: IO ()
test2 = do
    let a = IntToken (> 1) "> 1"
    let b = IntToken (> 2) "> 2"
    let c = a + b
    print c

test3 :: IO ()
test3 = do
    let a = IntToken (> 1 && <= 2) "> 1 && <= 2"
    let b = IntToken (> 2 && <= 3) "> 2 && <= 3"
    let c = a + b
    print c
