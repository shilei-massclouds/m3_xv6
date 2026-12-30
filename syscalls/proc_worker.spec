current:
    trap_frame: TrapFrame = newTrapFrame()
    ofiles: Ofiles = newOfiles()

entry():
    let fd = current.trap_frame.sys_open()
    assert(fd == current.trap_frame.a0.toInt())
