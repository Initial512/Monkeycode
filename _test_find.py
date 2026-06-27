f=open(r'C:\Users\ROG\Documents\code\monkeycode\tui.py','rb')
data=f.read()
f.close()
idx=data.find(b'RESET')
LF=b'\n'
CRLF=b'\r\n'
# Build literal \033 (0x5c 0x30 0x33 0x33)
bs033 = bytes([0x5c, 0x30, 0x33, 0x33])
target = b'RESET = "' + bs033 + b'[0m"' + LF
target_crlf = b'RESET = "' + bs033 + b'[0m"' + CRLF
print(f'target LF  hex: {target.hex(" ")}')
print(f'target CRLF hex: {target_crlf.hex(" ")}')
print(f'actual hex:   {data[idx:idx+len(target_crlf)].hex(" ")}')
print(f'LF  match: {data.find(target)}')
print(f'CRLF match: {data.find(target_crlf)}')
