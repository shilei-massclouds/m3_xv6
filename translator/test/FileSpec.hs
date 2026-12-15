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
    (setup, paths) <- checkTraces Nothing Generated.verification
    let proved = [() | (_, [Proved]) <- paths]
        refuted = [() | (_, [Refuted _]) <- paths]
        accesses slot = map ((slot ++ ":file.spec:") ++) ["9:read-content", "10:read-offset", "12:write-content", "13:write-offset"]
        first = accesses "Proc0"
        second = accesses "Proc1"
        bothNonempty = ["P1B2", "P1B2"]
        lostUpdate = bothNonempty ++ take 2 first ++ take 2 second ++ drop 2 first ++ drop 2 second
    case (length paths, length proved, length refuted) of
        (73, 7, 66) | all (Prelude.== Proved) setup -> pure ()
        counts -> fail ("Unexpected File interleaving results: " ++ show counts)
    case (lookup (unwords (bothNonempty ++ first ++ second)) paths,
          lookup (unwords (bothNonempty ++ second ++ first)) paths) of
        (Just [Proved], Just [Proved]) -> pure ()
        _ -> fail "Both serial orders must prove the postcondition."
    replayed <- checkTraces (Just lostUpdate) Generated.verification
    case replayed of
        (_, [(trace, [Refuted _])]) | trace Prelude.== unwords lostUpdate -> pure ()
        _ -> fail ("Expected to replay exactly one lost-update counterexample: " ++ show replayed)
