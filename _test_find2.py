f=open(r'C:\Users\ROG\Documents\code\monkeycode\tui.py','rb')
data=f.read()
f.close()
for kw in [b'_write_text', b'Simple', b'TuiPermission', b'#']:
    idx = data.find(kw)
    if idx >= 0:
        ctx = data[max(0,idx-10):idx+40]
        print(f'{kw.decode()} at {idx}: ...{ctx}...')
    else:
        print(f'{kw.decode()} NOT FOUND')
