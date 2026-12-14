module IntToken where

data IntToken = IntToken {
    constraints :: Int -> Bool,
    text :: String
}

instance Show IntToken where
    show = text
