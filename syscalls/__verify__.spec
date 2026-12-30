atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*

globals:
    file_table: FileTable = newFileTable()
    inode_table: InodeTable = newInodeTable()
    root_dirents: [Dentry] = newList(4, [
        newDentry(newString(), 2),
        newDentry(newString(), 3),
        newDentry(newString(), 4),
        newDentry(newString(), 5)
    ])

refs:
    DentryRef: ListItemRef<Dentry, self.root_dirents, Int>

scenario:
    sys_open
