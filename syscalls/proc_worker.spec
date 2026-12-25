locals:
    trap_frame: TrapFrame = newTrapFrame()
    fd: Int = newInt()

entry():
    let fd = current.trap_frame.sys_open()
    current.fd = fd
