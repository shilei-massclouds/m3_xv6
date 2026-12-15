{-# LANGUAGE OverloadedRecordDot #-}

module Main (main) where

import Prelude hiding ((==), (>=))
import qualified File
import Primitives.IntToken (Proof, ensure, refineBy, runProof, (==), (>=))
import qualified Primitives.StringToken as Strings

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
    let (updated, count) = File.write (initial, Strings.slice 0 0 message)
    ensure (count == 0)
    ensure (updated.id == initial.id)
    ensure (updated.offset == initial.offset)
    ensure (updated.content == initial.content)

overwriteWithinFile :: Proof ()
overwriteWithinFile = do
    initial <- File.newFile
    message <- Strings.newStringToken
    let (content, _) = refineBy (\token -> token.len >= 8) initial.content
        (bytes, _) = refineBy (\token -> token.len == 3) message
        file = initial {File.content = content, File.offset = 2}
        (updated, count) = File.write (file, bytes)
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
    message <- Strings.newStringToken
    let (content, _) = refineBy (\token -> token.len == 4) initial.content
        (bytes, _) = refineBy (\token -> token.len >= 3) message
        file = initial {File.content = content, File.offset = 2}
        (updated, count) = File.write (file, bytes)
    ensure (count == bytes.len)
    ensure (updated.id == file.id)
    ensure (updated.offset == 2 + bytes.len)
    ensure (updated.content.len == updated.offset)
    ensure (Strings.slice 0 2 updated.content == Strings.slice 0 2 content)
    ensure (Strings.sliceFrom 2 updated.content == bytes)
