module Primitives.ID.Internal (ID(..), anonymousID) where

newtype ID = ID Integer
    deriving (Eq)

anonymousID :: ID
anonymousID = ID (-1)
