locals:
    payload: String = newString()
    ret: Int = newInt()

entry():
    local.ret = global.mailbox.deliver(local.payload)
    local.ret = local.ret + 1
