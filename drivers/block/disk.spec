props:
    sectors: [Sector] = newSectors(8)
    lock: SpinLock = newSpinLock()

read(sector_no: Int) -> String:
    RETURN self.sectors[sector_no]

write(sector_no: Int, bytes: String):
    self.sectors[sector_no] = bytes
    let read_back = self.sectors[sector_no]
    ensures(read_back == bytes)
