module Verification.Control (Current, current, await, Effect(..)) where

import Primitives.IntToken (Predicate)

-- A capability supplied by the interpreter for the process executing an access.
-- Effects are committed to that process; the spec cannot store or copy a Proc.
newtype Current = Current {await :: Predicate -> Effect}

current :: Current
current = Current Await

data Effect = Await Predicate | NotifyAll
