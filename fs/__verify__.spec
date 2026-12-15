
globals:
    file: File = newFile()
    proc0: Proc = newProc()
    proc1: Proc = newProc()

main():
    let old_content = global.file.content
    let old_offset = global.file.offset
    let msg0 = newString()
    let msg1 = newString()

    self.proc0.set(msg=msg0)
    self.proc1.set(msg=msg1)

    START self.proc0, self.proc1
    JOIN self.proc0, self.proc1

    let new_content = self.file.content
    let new_offset = self.file.offset

    ensures(
        new_offset == msg0.len + msg1.len &&
        new_content[0:old_offset] == old_content[0:old_offset] &&
        new_content[new_offset:] == old_content[new_offset:] &&
        (
            new_content[old_offset:new_offset] == msg0 ++ msg1 ||
            new_content[old_offset:new_offset] == msg1 ++ msg0
        )
    )
