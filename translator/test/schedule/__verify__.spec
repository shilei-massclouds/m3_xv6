globals:
    mailbox: Mailbox = newMailbox()
    worker0: Worker = newWorker()
    worker1: Worker = newWorker()

main():
    let payload0 = global.worker0.payload
    let payload1 = global.worker1.payload
    let written = global.mailbox.replaceContents(payload0)
    let old_contents = global.mailbox.snapshot()
    START global.worker0, global.worker1
    JOIN global.worker0, global.worker1
    let new_contents = global.mailbox.snapshot()
    assert(written == payload0.len && old_contents == payload0)
    if True:
        assert(new_contents[0:] == old_contents ++ payload0 ++ payload1)
    if False:
        assert(payload0.len < 0)
