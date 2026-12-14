
props:
    file: File = File()
    proc0: Proc = Proc()
    proc1: Proc = Proc()

main():
    let old_content = self.file.content
    let old_offset = self.file.offset
    let msg0 = String()
    let msg1 = String()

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
