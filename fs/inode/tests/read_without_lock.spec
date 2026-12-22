import "../inode.spec"
import "./support/unlockedreader.spec"

atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*

globals:
    inode: Inode = newInode()
    proc0: UnlockedReader = newUnlockedReader()
    proc1: UnlockedReader = newUnlockedReader()

main():
    START global.proc0, global.proc1
    JOIN global.proc0, global.proc1
    ensures(True)
