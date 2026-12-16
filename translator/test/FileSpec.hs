{-# LANGUAGE OverloadedRecordDot #-}

module FileSpec (main) where

import Prelude hiding ((==), (>=))
import qualified File
import qualified Main as Generated
import qualified Prelude
import Primitives.IntToken (IntToken, Predicate, Proof, ProofResult(..), ensure, runProof, (.&&.), (==), (>=))
import qualified Primitives.StringToken as Strings
import Verification.Paths (Paths, branch, checkTraces, forPaths)

main :: IO ()
main = do
    runProof emptyWrite
    putStrLn "Passed: empty write"
    runProof overwriteWithinFile
    putStrLn "Passed: overwrite within the file"
    runProof extendPastEOF
    putStrLn "Passed: write past the end of the file"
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

checkWhen :: Predicate -> Paths result -> (result -> Proof ()) -> Proof ()
checkWhen condition paths verify =
    forPaths (branch 0 condition (Just <$> paths) (pure Nothing)) (maybe (pure ()) verify)

interleavings :: IO ()
interleavings = do
    let accesses slot =
            map ((slot ++ ":") ++) ["file.spec:10:read-content", "file.spec:11:read-offset", "spinlock.spec:6:swap_until"]
            ++ ["P2B1"]
            ++ map ((slot ++ ":") ++) ["file.spec:14:write-content", "file.spec:15:write-offset", "spinlock.spec:9:store_notify"]
        first = accesses "Proc0"
        second = accesses "Proc1"
        bothNonempty = ["P1B2", "P1B2"]
        lostUpdate = bothNonempty ++ take 2 first ++ take 2 second ++ drop 2 first ++ drop 2 second
    mapM_ (checkReplay True) [bothNonempty ++ first ++ second, bothNonempty ++ second ++ first]
    checkReplay False lostUpdate
    -- A failed attempt can interleave the holder's writes, then wait until release.
    let waiting = bothNonempty ++ take 2 first ++ take 2 second ++ take 3 (drop 2 first)
            ++ ["Proc1:spinlock.spec:6:swap_until", "P2B2"] ++ drop 5 first ++ drop 2 second
    checkReplay False waiting
    (setup, paths) <- checkTraces Nothing Generated.verification
    case ([() | (_, [Proved]) <- paths], [() | (_, [Refuted _]) <- paths]) of
        (_ : _, _ : _) | all (Prelude.== Proved) setup,
            all (\(_, results) -> case results of [Proved] -> True; [Refuted _] -> True; _ -> False) paths -> pure ()
        _ -> fail ("All File paths should complete, including stale-read counterexamples: " ++ show (setup, paths))
  where
    checkReplay expected decisions = do
        (setup, paths) <- checkTraces (Just decisions) (Generated.verificationWithLimit 48)
        case paths of
            [(trace, [result])] | trace Prelude.== unwords decisions, all (Prelude.== Proved) setup ->
                case (expected, result) of
                    (True, Proved) -> pure ()
                    (False, Refuted _) -> pure ()
                    _ -> fail ("Unexpected replay result: " ++ show result)
            _ -> fail ("Expected exactly the selected path: " ++ show (setup, paths))
