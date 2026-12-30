props:
    a0: Reg = Reg.emptyReg()
    a1: Reg = Reg.emptyReg()

sys_open() -> Int:
    let path = self.a0.toString()
    let omode = self.a1.toInt()

    let namei = newNameI(path)
    let inode_ref = namei.toInode()

    let file_ref = global.file_table.alloc()
    IF file_ref /= NullRef:
        let fd = current.ofiles.alloc(file_ref)
        file_ref.setup(inode_ref)
        self.a0 = Reg.Int(fd)
        RETURN fd
    self.a0 = Reg.Int(-1)
    RETURN -1
