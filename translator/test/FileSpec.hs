{-# LANGUAGE OverloadedRecordDot #-}

module Main (main) where

import Prelude hiding ((==), (>=))
import qualified File
import Primitives.IntToken (IntToken, Predicate, Proof, ensure, runProof, (.&&.), (==), (>=))
import qualified Primitives.StringToken as Strings
import Verification.Paths (Paths, branch, forPaths)

main :: IO ()
main = do
    runProof emptyWrite
    putStrLn "Passed: empty write"
    runProof overwriteWithinFile
    putStrLn "Passed: overwrite within the file"
    runProof extendPastEOF
    putStrLn "Passed: write past the end of the file"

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
