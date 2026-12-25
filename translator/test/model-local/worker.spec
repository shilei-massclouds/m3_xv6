locals:
    port: Port = newPort()
    result: Int = newInt()

entry():
    let value = current.port.read_value()
    let old = current.port.bump(1)
    let flag = current.port.read_global()
    current.result = value + old + flag
