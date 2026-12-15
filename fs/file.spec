
props:
    content: String = newString()
    offset: Int = newInt()

write(bytes: String) -> Int:
    let content = self.content
    let offset = self.offset
    let bytes_len = bytes.len
    let new_offset = offset + bytes_len

    IF bytes_len == 0:
        RETURN 0

    self.content = content[0:offset] ++ bytes ++ content[new_offset:]
    self.offset = new_offset

    RETURN bytes_len
