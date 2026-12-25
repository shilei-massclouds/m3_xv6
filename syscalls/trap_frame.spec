props:
    a0: Reg = Reg.String(newString())
    a1: Reg = Reg.Int(newInt())

sys_open() -> Int:
    let a0 = self.a0
    let a1 = self.a1
    let path = toString(a0)
    let omode = toInt(a1)

    let namei = newNameI(path)
    let inode_ref = namei.go()

    let file_ref = global.file_table.alloc()
    let fd = local.ofiles.alloc(file_ref)

    file_ref.setup(inode_ref)
    RETURN fd
