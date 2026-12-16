module Verification.Steps
    ( Cursor(..), RunState(..), Notification(..), Value(..), Frame(..), Machine(..), Step(..), Progress(..)
    , defaultMaxSteps, start, bind, get, asInt, asString, asBool, asID
    , advance, runProgram, wake
    ) where

import Primitives.AtomicBool (BoolToken)
import Primitives.ID (ID)
import Primitives.IntToken (IntToken, Predicate)
import Primitives.StringToken (StringToken)
import Verification.Control (Effect(..))
import Verification.Paths (Paths, branch, stopAtLimit, stopWaiting)

data Cursor = At Int | Done deriving (Eq, Show)

data RunState = Running | BusyCheck deriving (Eq, Show)

data Notification = Quiet | Broadcast deriving (Eq, Show)

data Value = VInt IntToken | VString StringToken | VBool BoolToken | VID ID | VUnit

data Hop = Hop Int [(String, Value)]

data Frame = Frame
    { locals :: [(String, Value)]
    , returnTo :: Maybe (Int, Maybe String)
    , nextHop :: Maybe Hop
    }

data Machine = Machine
    { cursor :: Cursor
    , runState :: RunState
    , frames :: [Frame]
    , instructionsRun :: !Int
    , result :: Maybe Value
    }

-- A program is immutable. Each process owns its pc, frames and instruction count.
data Step shared
    = Local (Frame -> Frame)
    | Shared String (shared -> Frame -> (shared, Frame))
    | SharedControl String Int (shared -> Frame -> (shared, Frame, Effect))
    | Branch Int (Frame -> Predicate) Int Int
    | Call Int [(String, Frame -> Value)] (Maybe String)
    | Return (Frame -> Value)
    | NextHop Int [(String, Frame -> Value)]
    | Goto Int

data Progress shared
    = Completed Machine
    | Blocked Machine
    | Suspended String Machine (shared -> Paths (shared, Machine, Notification))

defaultMaxSteps :: Int
defaultMaxSteps = 48

start :: Int -> [(String, Value)] -> Machine
start address bindings = Machine (At address) Running [Frame bindings Nothing Nothing] 0 Nothing

wake :: Machine -> Machine
wake machine = case cursor machine of
    Done -> machine
    At _ -> machine {runState = Running}

bind :: String -> Value -> Frame -> Frame
bind name value frame = frame {locals = (name, value) : filter ((/= name) . fst) (locals frame)}

get :: String -> Frame -> Value
get name frame = maybe (error ("Missing local: " ++ name)) id (lookup name (locals frame))

asInt :: Value -> IntToken
asInt (VInt value) = value
asInt _ = error "Expected Int"

asString :: Value -> StringToken
asString (VString value) = value
asString _ = error "Expected String"

asBool :: Value -> BoolToken
asBool (VBool value) = value
asBool _ = error "Expected Bool"

asID :: Value -> ID
asID (VID value) = value
asID _ = error "Expected ID"

advance :: Int -> Int -> [Step shared] -> Machine -> Paths (Progress shared)
advance limit otherSteps program machine = case cursor machine of
    Done -> pure (Completed machine)
    At pc
        | runState machine == BusyCheck -> pure (Blocked machine)
        | instructionsRun machine + otherSteps >= limit -> stopAtLimit limit
        | otherwise -> case frames machine of
            [] -> error "Running pc without a call frame"
            frame : callers -> execute pc frame callers
  where
    instruction pc = case drop pc program of
        step : _ | pc >= 0 -> step
        _ -> error ("Invalid pc: " ++ show pc)
    continue updated = advance limit otherSteps program updated
    tick pc stack = machine
        {cursor = At pc, frames = stack, instructionsRun = instructionsRun machine + 1}
    arguments frame = map (\(name, value) -> (name, value frame))
    execute pc frame callers = case instruction pc of
        Local update -> continue (tick (pc + 1) (update frame : callers))
        Shared label access -> pure $ Suspended label machine $ \shared ->
            let (updated, nextFrame) = access shared frame
            in pure (updated, tick (pc + 1) (nextFrame : callers), Quiet)
        SharedControl label point access -> pure $ Suspended label machine $ \shared ->
            let (updated, nextFrame, effect) = access shared frame
                successful = tick (pc + 1) (nextFrame : callers)
                waiting = (tick pc (nextFrame : callers)) {runState = BusyCheck}
            in case effect of
                NotifyAll -> pure (updated, successful, Broadcast)
                Await condition -> branch point condition
                    (pure (updated, successful, Quiet))
                    (pure (updated, waiting, Quiet))
        Branch point condition yes no ->
            branch point (condition frame)
                (continue (tick yes (frame : callers)))
                (continue (tick no (frame : callers)))
        Call target values destination ->
            let callee = Frame (arguments frame values) (Just (pc + 1, destination)) Nothing
            in continue (tick target (callee : frame : callers))
        NextHop target values ->
            let updated = frame {nextHop = Just (Hop target (arguments frame values))}
            in continue (tick (pc + 1) (updated : callers))
        Goto target -> continue (tick target (frame : callers))
        Return value -> case nextHop frame of
            Just (Hop target values) ->
                -- Consume the override only on normal return; reuse this call level.
                continue (tick target (Frame values (returnTo frame) Nothing : callers))
            Nothing -> case (returnTo frame, callers) of
                (Just (target, destination), caller : rest) ->
                    let updated = maybe caller (\name -> bind name (value frame) caller) destination
                    in continue (tick target (updated : rest))
                (Nothing, []) -> pure (Completed (machine
                    {cursor = Done, frames = [], instructionsRun = instructionsRun machine + 1,
                     result = Just (value frame)}))
                _ -> error "Invalid return frame"

runProgram :: Int -> [Step shared] -> shared -> Machine -> Paths (shared, Value)
runProgram limit program shared machine = do
    progress <- advance limit 0 program machine
    case progress of
        Completed final -> case result final of
            Just value -> pure (shared, value)
            Nothing -> error "Completed method has no result"
        Blocked _ -> stopWaiting
        Suspended _ _ access -> do
            (updated, rest, notification) <- access shared
            runProgram limit program updated (if notification == Broadcast then wake rest else rest)
