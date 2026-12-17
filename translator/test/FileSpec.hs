{-# LANGUAGE OverloadedRecordDot #-}

module FileSpec (main) where

import Prelude hiding ((==), (>=))
import Data.List (isPrefixOf, isSuffixOf)
import qualified File
import qualified Main as Generated
import qualified Prelude
import Primitives.IntToken (IntToken, Predicate, Proof, ProofResult(..), ensure, runProof, (.&&.), (==), (>=))
import qualified Primitives.StringToken as Strings
import Verification.Paths (Paths, branch, checkTraces, forPaths)
import qualified Verification.Steps as VM

main :: IO ()
main = do
    runProof emptyWrite
    putStrLn "Passed: empty write"
    runProof overwriteWithinFile
    putStrLn "Passed: overwrite within the file"
    runProof extendPastEOF
    putStrLn "Passed: write past the end of the file"
    runProof readPastEOF
    putStrLn "Passed: read past the end advances by bytes read"
    interleavings
    putStrLn "Passed: shared write interleavings and replay"

emptyWrite :: Proof ()
emptyWrite = do
    initial <- File.newFile
    message <- Strings.newStringToken
    forPaths (File.write (initial, Strings.slice 0 0 message)) $ \(updated, count) -> do
        ensure (count == 0)
        ensure (updated.id == initial.id)
        ensure (updated.offset == initial.offset)
        ensure (updated.content == initial.content)
        case (Strings.stringTokenID updated.content, Strings.stringTokenID initial.content) of
            (Just actual, Just expected) -> ensure (actual == expected)
            _ -> ensure ((0 :: IntToken) == 1)

overwriteWithinFile :: Proof ()
overwriteWithinFile = do
    initial <- File.newFile
    bytes <- Strings.newStringToken
    let content = initial.content
        file = initial {File.offset = 2}
    checkWhen (content.len >= 8 .&&. bytes.len == 3) (File.write (file, bytes)) $ \(updated, count) -> do
        ensure (count == 3)
        ensure (updated.id == file.id)
        ensure (updated.offset == 5)
        ensure (updated.content.len == content.len)
        ensure (Strings.slice 0 2 updated.content == Strings.slice 0 2 content)
        ensure (Strings.slice 2 5 updated.content == bytes)
        ensure (Strings.sliceFrom 5 updated.content == Strings.sliceFrom 5 content)

extendPastEOF :: Proof ()
extendPastEOF = do
    initial <- File.newFile
    bytes <- Strings.newStringToken
    let content = initial.content
        file = initial {File.offset = 2}
    checkWhen (content.len == 4 .&&. bytes.len >= 3) (File.write (file, bytes)) $ \(updated, count) -> do
        ensure (count == bytes.len)
        ensure (updated.id == file.id)
        ensure (updated.offset == 2 + bytes.len)
        ensure (updated.content.len == updated.offset)
        ensure (Strings.slice 0 2 updated.content == Strings.slice 0 2 content)
        ensure (Strings.sliceFrom 2 updated.content == bytes)

readPastEOF :: Proof ()
readPastEOF = do
    initial <- File.newFile
    let content = initial.content
        file = initial {File.offset = 2}
    checkWhen (content.len == 4) (File.read (file, 5)) $ \(updated, bytes) -> do
        ensure (bytes == Strings.slice 2 4 content)
        ensure (updated.offset == 4)
        ensure (updated.content == content)

checkWhen :: Predicate -> Paths result -> (result -> Proof ()) -> Proof ()
checkWhen condition paths verify =
    forPaths (branch 0 condition (Just <$> paths) (pure Nothing)) (maybe (pure ()) verify)

interleavings :: IO ()
interleavings = do
    let lockAcquired = "P2B1"
        attempt slot = access File.program slot "spinlock.spec" "swap_until"
        acquire slot = [attempt slot, lockAcquired]
        writeBody = case [start | VM.Branch 1 _ _ start <- File.program] of
            [start] -> takeWhile beforeReturn (drop start File.program)
            _ -> error "Expected a single branch for empty writes"
        critical slot = map (access writeBody slot "file.spec")
            ["read-content", "read-offset", "write-content", "write-offset"]
        release slot = [access File.program slot "spinlock.spec" "store_notify"]
        accesses slot = acquire slot ++ critical slot ++ release slot
        first = accesses "Proc0"
        second = accesses "Proc1"
        bothNonempty = ["P1B2", "P1B2"]
        -- The contender fails between the holder's writes, waits, then retries
        -- after release before reading either field.
        waiting holder contender = bothNonempty ++ acquire holder ++ take 3 (critical holder)
            ++ [attempt contender, "P2B2"] ++ drop 3 (critical holder)
            ++ release holder ++ accesses contender
    mapM_ (\decisions -> checkReplay ([lockAcquired] ++ decisions ++ [lockAcquired]))
        [ bothNonempty ++ first ++ second
        , bothNonempty ++ second ++ first
        , waiting "Proc0" "Proc1"
        , waiting "Proc1" "Proc0"
        ]
    (setup, paths) <- checkTraces Nothing Generated.verification
    if not (null paths) && all (Prelude.== Proved) setup
        && all ((Prelude.== [Proved]) . snd) paths
        then pure () else fail ("All protected File paths should complete and prove: " ++ show (setup, paths))
  where
    beforeReturn (VM.Return _) = False
    beforeReturn _ = True
    checkReplay decisions = do
        (setup, paths) <- checkTraces (Just decisions) (Generated.verificationWithLimit 48)
        case paths of
            [(trace, [Proved])] | trace Prelude.== unwords decisions, all (Prelude.== Proved) setup -> pure ()
            _ -> fail ("Expected exactly the selected path to prove: " ++ show (setup, paths))

-- Resolve source locations from the generated labels so blank lines in a spec
-- do not change the replay expectations.
access :: [VM.Step File.File] -> String -> String -> String -> String
access program slot file operation = case
    [label | instruction <- program,
        label <- case instruction of
            VM.Shared name _ -> [name]
            VM.SharedControl name _ _ -> [name]
            _ -> [],
        (file ++ ":") `isPrefixOf` label, (":" ++ operation) `isSuffixOf` label] of
    [label] -> slot ++ ":" ++ label
    labels -> error ("Expected one access: " ++ show (file, operation, labels))
