{-# LANGUAGE OverloadedRecordDot #-}

module FileSpec (main) where

import Prelude hiding ((==), (>=))
import qualified File
import qualified Inode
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
    runProof extendPastHole
    putStrLn "Passed: write through a hole"
    runProof readPastEOF
    putStrLn "Passed: read past the end advances by bytes read"
    interleavings
    putStrLn "Passed: shared write interleavings preserve the file invariant"

emptyWrite :: Proof ()
emptyWrite = do
    initial <- File.newFile
    message <- Strings.newStringToken
    forPaths (File.write (initial, Strings.slice 0 0 message)) $ \(updated, count) -> do
        ensure (count == 0)
        ensure (updated.id == initial.id)
        ensure (updated.offset == initial.offset)
        ensure (updated.inode.content == initial.inode.content)
        case (Strings.stringTokenID updated.inode.content, Strings.stringTokenID initial.inode.content) of
            (Just actual, Just expected) -> ensure (actual == expected)
            _ -> ensure ((0 :: IntToken) == 1)

overwriteWithinFile :: Proof ()
overwriteWithinFile = do
    initial <- File.newFile
    bytes <- Strings.newStringToken
    let content = initial.inode.content
        file = initial {File.offset = 2}
    checkWhen (content.len >= 8 .&&. bytes.len == 3) (File.write (file, bytes)) $ \(updated, count) -> do
        ensure (count == 3)
        ensure (updated.id == file.id)
        ensure (updated.offset == 5)
        ensure (updated.inode.content.len == content.len)
        ensure (Strings.slice 0 2 updated.inode.content == Strings.slice 0 2 content)
        ensure (Strings.slice 2 5 updated.inode.content == bytes)
        ensure (Strings.sliceFrom 5 updated.inode.content == Strings.sliceFrom 5 content)

extendPastEOF :: Proof ()
extendPastEOF = do
    initial <- File.newFile
    bytes <- Strings.newStringToken
    let content = initial.inode.content
        file = initial {File.offset = 2}
    checkWhen (content.len == 4 .&&. bytes.len >= 3) (File.write (file, bytes)) $ \(updated, count) -> do
        ensure (count == bytes.len)
        ensure (updated.id == file.id)
        ensure (updated.offset == 2 + bytes.len)
        ensure (updated.inode.content.len == updated.offset)
        ensure (Strings.slice 0 2 updated.inode.content == Strings.slice 0 2 content)
        ensure (Strings.sliceFrom 2 updated.inode.content == bytes)

extendPastHole :: Proof ()
extendPastHole = do
    initial <- File.newFile
    bytes <- Strings.newStringToken
    let content = initial.inode.content
        file = initial {File.offset = 2}
    checkWhen (content.len == 1 .&&. bytes.len == 1) (File.write (file, bytes)) $ \(updated, count) -> do
        ensure (count == 1)
        ensure (updated.offset == 3)
        ensure (updated.inode.content.len == 3)
        ensure (Strings.slice 0 1 updated.inode.content == Strings.slice 0 1 content)
        ensure (Strings.slice 1 2 updated.inode.content == Strings.repeatByte 0 1)
        ensure (Strings.slice 2 3 updated.inode.content == bytes)

readPastEOF :: Proof ()
readPastEOF = do
    initial <- File.newFile
    let content = initial.inode.content
        file = initial {File.offset = 2}
    checkWhen (content.len == 4) (File.read (file, 5)) $ \(updated, bytes) -> do
        ensure (bytes == Strings.slice 2 4 content)
        ensure (updated.offset == 4)
        ensure (updated.inode.content == content)

checkWhen :: Predicate -> Paths result -> (result -> Proof ()) -> Proof ()
checkWhen condition paths verify =
    forPaths (branch 0 condition (Just <$> paths) (pure Nothing)) (maybe (pure ()) verify)

interleavings :: IO ()
interleavings = do
    (setup, paths) <- checkTraces Nothing Generated.verification
    let hasRefutation (_, results) = any isRefuted results
        isRefuted (Refuted _) = True
        isRefuted _ = False
        allProved (_, results) = all (Prelude.== Proved) results
    if not (null paths) && all (Prelude.== Proved) setup && all allProved paths
            && not (any hasRefutation paths)
        then pure () else fail ("Expected no File counterexample: " ++ show (setup, paths))
