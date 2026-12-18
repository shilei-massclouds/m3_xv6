atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*
    Inode.{write, read}

globals:
    file: File = newFile()

scenario:
    race_writers
