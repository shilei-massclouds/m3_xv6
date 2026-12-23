locals:
    payload: String = newString()
    ret: Int = newInt()

entry():
    global.mailbox.deliver(current.payload)
    current.ret = current.ret + 1
