module Verification.Steps
    ( Cursor(..), RunState(..), Notification(..), Value(..), Frame(..), Machine(..), Step(..), Progress(..)
    , defaultMaxSteps, start, bind, get, completedLocal, asInt, asString, asBool, asID
    , advance, runProgram, wake
    ) where

import Primitives.AtomicBool (BoolToken)
import Primitives.ID (ID)
import Primitives.IntToken (IntToken, Predicate)
import Primitives.StringToken (StringToken)
import Verification.Control (Current, Effect(..), current)
import Verification.Paths (Paths, assertAt, branch, stopAtLimit, stopWaiting)

data Cursor = At Int | Done deriving (Eq, Show)

data RunState = Running | BusyCheck deriving (Eq, Show)

data Notification = Quiet | Broadcast deriving (Eq, Show)

data Value = VInt IntToken | VString StringToken | VBool BoolToken | VID ID | VUnit

data Hop = Hop (Maybe String) Int [(String, Value)]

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
    , schedulerSteps :: !Int
    , result :: Maybe Value
    , savedEntryLocals :: Maybe [(String, Value)]
    }

-- A program is immutable. Each process owns its pc, frames and execution counters.
data Step shared
    = Local (Frame -> Frame)
    | Shared String (Current -> shared -> Frame -> (shared, Frame))
    | SharedControl String Int (Current -> shared -> Frame -> (shared, Frame, Effect))
    | Branch Int (Frame -> Predicate) Int Int
    | Assert String (Frame -> Predicate)
    | Call Int [(String, Frame -> Value)] (Maybe String)
    | AtomicCall String Int [(String, Frame -> Value)] (Maybe String)
    | Return (Frame -> Value)
    | NextHop Int [(String, Frame -> Value)]
    | AtomicNextHop String Int [(String, Frame -> Value)]
    | Goto Int

data Progress shared
    = Completed Machine
    | Blocked Machine
    | Suspended String Machine (Current -> shared -> Paths (shared, Machine, Notification))

defaultMaxSteps :: Int
defaultMaxSteps = 48

start :: Int -> [(String, Value)] -> Machine
start address bindings = Machine (At address) Running [Frame bindings Nothing Nothing] 0 0 Nothing Nothing

wake :: Machine -> Machine
wake machine = case cursor machine of
    Done -> machine
    At _ -> machine {runState = Running}

bind :: String -> Value -> Frame -> Frame
bind name value frame = frame {locals = (name, value) : filter ((/= name) . fst) (locals frame)}

get :: String -> Frame -> Value
get name frame = maybe (error ("Missing local: " ++ name)) id (lookup name (locals frame))

completedLocal :: String -> Machine -> Maybe Value
completedLocal name machine = case cursor machine of
    Done -> savedEntryLocals machine >>= lookup name
    At _ -> Nothing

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
        | schedulerSteps machine + otherSteps >= limit -> stopAtLimit limit
        | otherwise -> case frames machine of
            [] -> error "Running pc without a call frame"
            frame : callers -> execute pc frame callers
  where
    instruction pc = case drop pc program of
        step : _ | pc >= 0 -> step
        _ -> error ("Invalid pc: " ++ show pc)
    continue updated = advance limit otherSteps program updated
    tick pc stack = machine
        { cursor = At pc
        , frames = stack
        , instructionsRun = instructionsRun machine + 1
        , schedulerSteps = schedulerSteps machine + 1
        }
    arguments frame = map (\(name, value) -> (name, value frame))
    atomic label target values resume = pure $ Suspended label machine $ \context shared -> do
        let entered = (start target values) {instructionsRun = instructionsRun machine + 1}
        (updated, final, notification) <- drain context limit 0 program shared entered
        let resumed = resume (returnedValue final)
        pure (updated, resumed
            { instructionsRun = instructionsRun final
            , schedulerSteps = schedulerSteps machine + 1
            }, notification)
    resumeCaller target destination caller rest value =
        tick target (maybe caller (\name -> bind name value caller) destination : rest)
    saveEntry frame updated = case savedEntryLocals updated of
        Nothing -> updated {savedEntryLocals = Just (locals frame)}
        Just _ -> updated
    finish frame value = saveEntry frame (machine
        { cursor = Done
        , frames = []
        , instructionsRun = instructionsRun machine + 1
        , schedulerSteps = schedulerSteps machine + 1
        , result = Just value
        })
    execute pc frame callers = case instruction pc of
        Local update -> continue (tick (pc + 1) (update frame : callers))
        Shared label access -> pure $ Suspended label machine $ \context shared ->
            let (updated, nextFrame) = access context shared frame
            in pure (updated, tick (pc + 1) (nextFrame : callers), Quiet)
        SharedControl label point access -> pure $ Suspended label machine $ \context shared ->
            let (updated, nextFrame, effect) = access context shared frame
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
        Assert source condition -> do
            assertAt source (condition frame)
            continue (tick (pc + 1) (frame : callers))
        Call target values destination ->
            let callee = Frame (arguments frame values) (Just (pc + 1, destination)) Nothing
            in continue (tick target (callee : frame : callers))
        AtomicCall label target values destination ->
            atomic label target (arguments frame values) (resumeCaller (pc + 1) destination frame callers)
        NextHop target values ->
            let updated = frame {nextHop = Just (Hop Nothing target (arguments frame values))}
            in continue (tick (pc + 1) (updated : callers))
        AtomicNextHop label target values ->
            let updated = frame {nextHop = Just (Hop (Just label) target (arguments frame values))}
            in continue (tick (pc + 1) (updated : callers))
        Goto target -> continue (tick target (frame : callers))
        Return value -> case nextHop frame of
            Just (Hop Nothing target values) ->
                -- Consume the override only on normal return; reuse this call level.
                let jumped = tick target (Frame values (returnTo frame) Nothing : callers)
                in continue (if null callers then saveEntry frame jumped else jumped)
            Just (Hop (Just label) target values) -> case (returnTo frame, callers) of
                (Just (address, destination), caller : rest) ->
                    atomic label target values (resumeCaller address destination caller rest)
                (Nothing, []) -> atomic label target values (finish frame)
                _ -> error "Invalid return frame"
            Nothing -> case (returnTo frame, callers) of
                (Just (target, destination), caller : rest) ->
                    continue (resumeCaller target destination caller rest (value frame))
                (Nothing, []) -> pure (Completed (finish frame (value frame)))
                _ -> error "Invalid return frame"

returnedValue :: Machine -> Value
returnedValue final = case result final of
    Just value -> value
    Nothing -> error "Completed method has no result"

runProgram :: Int -> [Step shared] -> shared -> Machine -> Paths (shared, Value)
runProgram limit program shared machine = do
    (updated, final, _) <- drain current limit 0 program shared machine
    pure (updated, returnedValue final)

drain :: Current -> Int -> Int -> [Step shared] -> shared -> Machine -> Paths (shared, Machine, Notification)
drain context limit otherSteps program = run Quiet
  where
    run pending shared machine = do
        progress <- advance limit otherSteps program machine
        case progress of
            Completed final -> pure (shared, final, pending)
            Blocked _ -> stopWaiting
            Suspended _ _ access -> do
                (updated, rest, notification) <- access context shared
                run (if notification == Broadcast then Broadcast else pending) updated rest
