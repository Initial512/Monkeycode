f=open(r'C:\Users\ROG\Documents\code\monkeycode\tui.py','rb')
data=f.read()
f.close()
# show from _write_text to TuiPermissionPrompter
start = data.find(b'def _write_text')
end = data.find(b'class TuiPermissionPrompter')
print(f'start={start} end={end}')
# show what's between
before = data[max(0,start-60):start]
print(f'Before _write_text: {before}')
between = data[start:end]
print(f'Between ({len(between)} bytes):')
print(between.decode("utf-8", errors="replace"))
