import "../file.spec"
import "./support/unlockedwriter.spec"

atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*

globals:
    file: File = newFile()
    proc0: UnlockedWriter = newUnlockedWriter()
    proc1: UnlockedWriter = newUnlockedWriter()

main():
    START global.proc0, global.proc1
    JOIN global.proc0, global.proc1
    ensures(True)
