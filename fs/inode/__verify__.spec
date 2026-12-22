atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*

globals:
    inode: Inode = newInode()

scenario:
    race_writers
    race_reader_writer
