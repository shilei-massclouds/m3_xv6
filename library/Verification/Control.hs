module Verification.Control (Current(..), current, withCurrent, Effect(..)) where

import Primitives.IntToken (Predicate)
import Primitives.ID (ID, anonymousID)

-- A capability supplied by the interpreter for the process executing an access.
-- Effects are committed to that process; the spec cannot store or copy a Proc.
data Current = Current
    { currentID :: ID
    , await :: Predicate -> Effect
    }

current :: Current
current = withCurrent anonymousID

withCurrent :: ID -> Current
withCurrent identity = Current identity Await

data Effect = Await Predicate | NotifyAll
