module Verification.Steps
    ( Cursor(..), RunState(..), Notification(..), Value(..), Frame(..), Machine(..), Step(..), Progress(..)
    , defaultMaxSteps, start, bind, get, completedLocal, asInt, asString, asBool, asID, asTuple, asRef, asMaybeRef
    , advance, runProgram, wake, setInitialLocal
    ) where

import Primitives.AtomicBool (BoolToken)
import Primitives.ID (ID)
import Primitives.IntToken (IntToken, Predicate, Proof)
import Primitives.StringToken (StringToken)
import Data.List (isPrefixOf)
import Verification.Paths (Paths, assertAt, branch, onPath, stopAtLimit, stopWaiting)

data Cursor = At Int | Done deriving (Eq, Show)

data RunState = Running | BusyCheck deriving (Eq, Show)

data Notification = Quiet | Broadcast deriving (Eq, Show)

data Value = VInt IntToken | VString StringToken | VBool BoolToken | VID ID | VUnit | VTuple [Value] | VSum Int Value
    | VRef IntToken | VMaybeRef (BoolToken, IntToken)

data Frame = Frame
    { locals :: [(String, Value)]
    , returnTo :: Maybe (Int, Maybe String)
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
    | Shared String Notification (shared -> Frame -> (shared, Frame))
    | Suspend Int
    | Branch Int (Frame -> Predicate) Int Int
    | Assert String (Frame -> Predicate)
    | Call Int [(String, Frame -> Value)] (Maybe String)
    | AtomicCall String Int [(String, Frame -> Value)] (Maybe String)
    | Alloc String (Proof Value)
    | Return (Frame -> Value)
    | Goto Int

data Progress shared
    = Completed Machine
    | Blocked Machine
    | Suspended String Machine (shared -> Paths (shared, Machine, Notification))

defaultMaxSteps :: Int
defaultMaxSteps = 48

start :: Int -> [(String, Value)] -> Machine
start address bindings = Machine (At address) Running [Frame bindings Nothing] 0 0 Nothing Nothing

wake :: Machine -> Machine
wake machine = case cursor machine of
    Done -> machine
    At _ -> machine {runState = Running}

setInitialLocal :: String -> Value -> Machine -> Machine
setInitialLocal key value machine = case frames machine of
    frame : rest -> machine {frames = bind key value frame : rest}
    [] -> machine {frames = [Frame [(key, value)] Nothing]}

bind :: String -> Value -> Frame -> Frame
bind name value frame = frame {locals = (name, value) : filter ((/= name) . fst) (locals frame)}

currentBindingsOf :: [(String, Value)] -> [(String, Value)]
currentBindingsOf bindings = filter (("current." `isPrefixOf`) . fst) bindings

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

asTuple :: Value -> [Value]
asTuple (VTuple values) = values
asTuple _ = error "Expected Tuple"

asRef :: Value -> IntToken
asRef (VRef value) = value
asRef _ = error "Expected Ref"

asMaybeRef :: Value -> (BoolToken, IntToken)
asMaybeRef (VMaybeRef value) = value
asMaybeRef _ = error "Expected MaybeRef"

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
    currentBindings frame = currentBindingsOf (locals frame)
    atomic label target values carried resume = pure $ Suspended label machine $ \shared -> do
        let entered = (start target (values ++ carried)) {instructionsRun = instructionsRun machine + 1}
        (updated, final, notification) <- drain limit 0 program shared entered
        let carriedBack = maybe [] currentBindingsOf (savedEntryLocals final)
            resumed = resume (returnedValue final) carriedBack
        pure (updated, resumed
            { instructionsRun = instructionsRun final
            , schedulerSteps = schedulerSteps machine + 1
            }, notification)
    resumeCaller target destination caller rest value carried =
        let resumedCaller = foldr (\(name, binding) frame -> bind name binding frame) caller carried
            boundCaller = maybe resumedCaller (\name -> bind name value resumedCaller) destination
        in tick target (boundCaller : rest)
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
        Shared label notification access -> pure $ Suspended label machine $ \shared ->
            let (updated, nextFrame) = access shared frame
            in pure (updated, tick (pc + 1) (nextFrame : callers), notification)
        Suspend target -> continue ((tick target (frame : callers)) {runState = BusyCheck})
        Branch point condition yes no ->
            branch point (condition frame)
                (continue (tick yes (frame : callers)))
                (continue (tick no (frame : callers)))
        Assert source condition -> do
            assertAt source (condition frame)
            continue (tick (pc + 1) (frame : callers))
        Call target values destination ->
            let callee = Frame (arguments frame values ++ currentBindings frame) (Just (pc + 1, destination))
            in continue (tick target (callee : frame : callers))
        AtomicCall label target values destination ->
            atomic label target (arguments frame values) (currentBindings frame)
                (\value carried -> resumeCaller (pc + 1) destination frame callers value carried)
        Alloc key allocator -> onPath allocator >>= \value ->
            continue (tick (pc + 1) (bind key value frame : callers))
        Goto target -> continue (tick target (frame : callers))
        Return value -> case (returnTo frame, callers) of
            (Just (target, destination), caller : rest) ->
                continue (resumeCaller target destination caller rest (value frame) (currentBindings frame))
            (Nothing, []) -> pure (Completed (finish frame (value frame)))
            _ -> error "Invalid return frame"

returnedValue :: Machine -> Value
returnedValue final = case result final of
    Just value -> value
    Nothing -> error "Completed method has no result"

runProgram :: Int -> [Step shared] -> shared -> Machine -> Paths (shared, Value)
runProgram limit program shared machine = do
    (updated, final, _) <- drain limit 0 program shared machine
    pure (updated, returnedValue final)

drain :: Int -> Int -> [Step shared] -> shared -> Machine -> Paths (shared, Machine, Notification)
drain limit otherSteps program = run Quiet
  where
    run pending shared machine = do
        progress <- advance limit otherSteps program machine
        case progress of
            Completed final -> pure (shared, final, pending)
            Blocked _ -> stopWaiting
            Suspended _ _ access -> do
                (updated, rest, notification) <- access shared
                run (if notification == Broadcast then Broadcast else pending) updated rest
