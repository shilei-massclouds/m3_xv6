atomic:
    IntToken.*
    StringToken.*
    AtomicBool.*
    Disk.*
    BufferCache.bget

globals:
    bcache: BufferCache = newBufferCache()

scenario:
    race_readers
