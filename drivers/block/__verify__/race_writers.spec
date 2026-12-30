main():
    let writer0 = newProcWriter()
    let writer1 = newProcWriter()

    let sector_no0 = writer0.sector_no
    let sector_no1 = writer1.sector_no
    let bytes0 = writer0.bytes
    let bytes1 = writer1.bytes

    START writer0, writer1
    JOIN writer0, writer1

    let (ret0, s0) = global.disk.read(sector_no0)
    let (ret1, s1) = global.disk.read(sector_no1)

    if ret0 == 0 && ret1 == 0 && sector_no0 != sector_no1:
        assert(s0 == bytes0 && s1 == bytes1)
    if ret0 == 0 && ret1 == 0 && sector_no0 == sector_no1:
        assert(s0 == bytes0 || s0 == bytes1)
