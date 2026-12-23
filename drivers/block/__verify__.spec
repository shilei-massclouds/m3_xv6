atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*

globals:
    disk: Disk = newDisk()

scenario:
    basic
    write_read
    race_writers
