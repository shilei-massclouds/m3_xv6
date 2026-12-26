locals:
    trap_frame: TrapFrame = newTrapFrame()
    ofiles: Ofiles = newOfiles()
    fd: Int = newInt()

entry():
    let fd = current.trap_frame.sys_open()
    current.fd = fd
