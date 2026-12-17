
props:
    content: String = newString()
    lock: SpinLock = newSpinLock()

write(bytes: String, offset: Int) -> Int:
    let is_held = self.lock.is_held()
    ensures(is_held)

    IF bytes.len == 0:
        RETURN 0

    IF offset < 0:
        RETURN -1

    let content = self.content
    IF offset > content.len:
        let pad_size = offset - content.len
        let zeros = repeatByte(0, pad_size)
        self.content = content ++ zeros

    let padded_content = self.content
    let new_offset = offset + bytes.len
    self.content = padded_content[0:offset] ++ bytes ++ padded_content[new_offset:]
    let new_content = self.content

    ensures(
        new_content == padded_content[0:offset] ++ bytes ++ padded_content[new_offset:]
    )

    RETURN bytes.len

size() -> Int:
    RETURN self.content.len

read(offset: Int, size: Int) -> String:
    let is_held = self.lock.is_held()
    ensures(is_held)
    let ret = self.content[offset: (offset + size)]
    RETURN ret
