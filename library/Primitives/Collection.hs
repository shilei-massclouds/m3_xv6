module Primitives.Collection
    ( Mux(..)
    , selectAt
    , updateFieldAt
    , findIndex
    ) where

import Prelude hiding ((==))
import Primitives.IntToken.Internal (IntToken, Predicate, TokenEquality((==)), selectInt)
import Primitives.AtomicBool (BoolToken, asPredicate, boolean, selectBool)
import Primitives.StringToken (StringToken, selectString)

class Mux a where
    mux :: Predicate -> a -> a -> a

instance Mux IntToken where
    mux = selectInt

instance Mux BoolToken where
    mux = selectBool

instance Mux StringToken where
    mux = selectString

selectAt :: Mux a => IntToken -> [a] -> a
selectAt index values = go (0 :: Int) values
  where
    go _ [] = error "selectAt: empty list"
    go _ [item] = item
    go offset (item : rest) =
        mux (index == (fromIntegral offset :: IntToken)) item (go (offset + 1) rest)

updateFieldAt :: Mux field => IntToken -> (item -> field) -> (field -> item -> item) -> field -> [item] -> [item]
updateFieldAt index getter setter replacement values =
    zipWith update [0 :: Int ..] values
  where
    update offset item =
        setter (mux (index == (fromIntegral offset :: IntToken)) replacement (getter item)) item

findIndex :: (item -> BoolToken) -> [item] -> (BoolToken, IntToken)
findIndex predicate values =
    foldr step (boolean False, 0) (zip [0 :: Int ..] values)
  where
    step (offset, item) (found, index) =
        let condition = asPredicate (predicate item)
        in ( mux condition (boolean True) found
           , mux condition (fromIntegral offset :: IntToken) index)
