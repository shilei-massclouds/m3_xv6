import "sector.spec"
import "../../fs/buffer/block.spec"

props:
    capability: Int = newInt()
    sectors: [Sector] = newSectors(self.capability)
    lock: SpinLock = newSpinLock()

read(index: Int) -> (Int, Sector):
    let cap = self.capability
    IF index < 0 || index >= cap:
        RETURN (-1, newSector())
    RETURN (0, self.sectors[index])

write(index: Int, sector: Sector) -> Int:
    let cap = self.capability
    IF index < 0 || index >= cap:
        RETURN -1

    self.sectors[index] = sector
    let read_back = self.sectors[index]
    ensures(read_back == sector)
    RETURN 0

rw(index: Int, isWriting: Bool) -> (Int, Block):
    let (ret, sector0) = self.read(index * 2)
    IF ret /= 0:
        RETURN (ret, newBlock())

    let (ret, sector1) = self.read(index * 2 + 1)
    IF ret /= 0:
        RETURN (ret, newBlock())

    let block = sector0 ++ sector1
    RETURN (0, block)
