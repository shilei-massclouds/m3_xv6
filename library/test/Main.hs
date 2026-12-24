import qualified Primitives.IDSpec as IDSpec
import qualified Primitives.AtomicBoolSpec as AtomicBoolSpec
import qualified Primitives.CollectionSpec as CollectionSpec
import qualified Primitives.IntTokenScenarios as IntTokenScenarios
import qualified Primitives.IntTokenSpec as IntTokenSpec
import qualified Primitives.StringTokenScenarios as StringTokenScenarios
import qualified Primitives.StringTokenSpec as StringTokenSpec
import System.Environment (getArgs)
import System.Exit (die)
import qualified Verification.StepsSpec as StepsSpec

main :: IO ()
main = do
    arguments <- getArgs
    case arguments of
        [] -> mapM_ runObject testObjects
        ["--list"] -> mapM_ (putStrLn . fst) testObjects
        ["--object", name] -> case lookup name testObjects of
            Just cases -> runObject (name, cases)
            Nothing -> die ("Unknown test object: " ++ name ++ ". Run `make list-tests` for available objects.")
        _ -> die "Expected --object <name> or --list."

testObjects :: [(String, [(String, IO ())])]
testObjects =
    [ ("ID", IDSpec.testCases)
    , ("AtomicBool", AtomicBoolSpec.testCases)
    , ("Collection", CollectionSpec.testCases)
    , ("Steps", StepsSpec.testCases)
    , ("IntToken", IntTokenSpec.testCases ++ IntTokenScenarios.testCases)
    , ("StringToken", StringTokenSpec.testCases ++ StringTokenScenarios.testCases)
    ]

runObject :: (String, [(String, IO ())]) -> IO ()
runObject (name, cases) = do
    putStrLn ("Testing: " ++ name)
    mapM_ runCase cases

runCase :: (String, IO ()) -> IO ()
runCase (name, action) = do
    action
    putStrLn ("Passed: " ++ name)
