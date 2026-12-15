module Primitives.ID.Internal (ID(..)) where

newtype ID = ID Integer
    deriving (Eq)
