props:
    path: String = newString()

toInode() -> InodeRef:
    let maybe = global.root_dirents.find(\d -> d.name == self.path)
    IF Just(dref) == maybe:
        let inum = dref.inum
        let ref = global.inode_table.iget(inum)
        RETURN ref
    RETURN NullRef
