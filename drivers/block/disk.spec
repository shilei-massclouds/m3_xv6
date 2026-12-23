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
