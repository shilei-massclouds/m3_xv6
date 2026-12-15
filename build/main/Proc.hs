{-# LANGUAGE OverloadedRecordDot #-}

module Proc (Cursor(..), CursorUpdate(..), Local(..), Proc(..), lookupStep, newProc) where

import Prelude hiding (id)
import File (File, write)
import Primitives.ID (ID, newID)
import Primitives.IntToken (Proof)
import Primitives.StringToken (StringToken, newStringToken)

type Args = ()
type Shared = File

newtype Local = Local {msg :: StringToken}

data Cursor = At Int | Done deriving (Eq)

data CursorUpdate = Advance | Jump Int | Finish

type Step = (Args, Local, Shared) -> (Args, Local, Shared, CursorUpdate)

data Proc = Proc {
    id :: ID,
    steps :: [Step],
    cursor :: Cursor,
    args :: Args,
    props :: Local
}

newProc :: Proof Proc
newProc = do
    identity <- newID
    initialMsg <- newStringToken
    pure Proc {id = identity, steps = [writeMsg], cursor = At 0, args = (), props = Local initialMsg}

writeMsg :: Step
writeMsg (currentArgs, local, shared) =
    let (nextShared, _) = write (shared, local.msg)
    in (currentArgs, local, nextShared, Advance)

lookupStep :: Int -> Proc -> Maybe Step
lookupStep position proc = lookup position (zip [0..] proc.steps)
