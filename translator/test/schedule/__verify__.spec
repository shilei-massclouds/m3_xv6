globals:
    mailbox: Mailbox = newMailbox()
    worker0: Worker = newWorker()
    worker1: Worker = newWorker()

main():
    let old_contents = global.mailbox.contents
    let payload0 = global.worker0.payload
    START global.worker0, global.worker1
    JOIN global.worker0, global.worker1
    ensures(global.mailbox.contents[0:] == old_contents && global.worker0.payload == payload0)
