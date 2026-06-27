import sys

fp = r"C:\Users\ROG\Documents\code\monkeycode\tui.py"
with open(fp, "rb") as f:
    data = f.read()

CRLF = bytes([13,10])
bs033 = bytes([0x5c, 0x30, 0x33, 0x33])
dai = bytes([0xe4, 0xbb, 0xa3, 0xe7, 0xa0, 0x81])
dot = bytes([0xe2, 0x97, 0x8f])

# 1. Add BLUE after RESET
reset_line = b'RESET = "' + bs033 + b'[0m"' + CRLF
idx = data.find(reset_line)
if idx < 0:
    print("RESET not found")
    sys.exit(1)
insert_pos = idx + len(reset_line)
blue_line = b'BLUE = "' + bs033 + b'[38;5;39m"' + CRLF
data = data[:insert_pos] + blue_line + data[insert_pos:]
print("BLUE added")

# 2. Find _write_text and TuiPermissionPrompter
write_text_start = data.find(b'def _write_text')
prompter_start = data.find(b'class TuiPermissionPrompter:' + CRLF)
if write_text_start < 0 or prompter_start < 0:
    print(f"markers fail")
    sys.exit(1)

original_write_text = data[write_text_start:prompter_start]

# Build new _write_text_stream as bytes
NL = bytes([10])
lines = []
lines.append(b"" + NL)
lines.append(("# " + chr(27969)+chr(24335)+chr(25991)+chr(26412)+chr(27010)+chr(26579)+chr(20989)+chr(25976)+chr(65306)+chr(26819)+chr(28204)+" " + chr(9679) + " " + chr(21069)+chr(32512)+chr(20006)+chr(22871)+chr(29992)+chr(34013)+chr(33394)+chr(27010)+chr(26579)+" + " + chr(20195)+chr(30721)+chr(22359)+chr(36793)+chr(26694)).encode("utf-8") + NL)
lines.append(b"def _write_text_stream(stdout: TextIO, text: str) -> None:" + NL)
lines.append(b"    import re" + NL)
lines.append(b"    lines = text.split(chr(10))" + NL)
lines.append(b"    _in_code_block = getattr(_write_text_stream, '_in_code_block', False)" + NL)
lines.append(b"    _code_block_buffer = getattr(_write_text_stream, '_code_block_buffer', [])" + NL)
lines.append(b"    for i, line in enumerate(lines):" + NL)
lines.append(b"        if i > 0:" + NL)
lines.append(b"            _write_text(stdout, chr(10))" + NL)
lines.append(b"            stdout.flush()" + NL)
lines.append(b"        stripped = line.lstrip()" + NL)
lines.append(b"        if stripped in ('[/" + dai + b"]','[/code]'):" + NL)
lines.append(b"            if _code_block_buffer:" + NL)
lines.append(("                _write_text(stdout, BLUE + chr(32) + chr(0x250c) + ' code ' + chr(0x2500) * 58 + RESET)").encode() + NL)
lines.append(b"                for buf_line in _code_block_buffer:" + NL)
lines.append(b"                    _write_text(stdout, chr(10) + BLUE + chr(32) + chr(0x2502) + chr(32) + buf_line + RESET)" + NL)
lines.append(b"                _write_text(stdout, chr(10) + BLUE + chr(32) + chr(0x2514) + chr(0x2500) * 64 + RESET)" + NL)
lines.append(b"                _code_block_buffer.clear()" + NL)
lines.append(b"            _write_text_stream._in_code_block = False" + NL)
lines.append(b"            _write_text_stream._code_block_buffer = []" + NL)
lines.append(b"            stdout.flush()" + NL)
lines.append(b"            continue" + NL)
lines.append(b"        if stripped in ('[" + dai + b"]','[code]'):" + NL)
lines.append(b"            _write_text_stream._in_code_block = True" + NL)
lines.append(b"            _write_text_stream._code_block_buffer = []" + NL)
lines.append(b"            continue" + NL)
lines.append(b"        if _in_code_block:" + NL)
lines.append(b"            _code_block_buffer.append(line)" + NL)
lines.append(b"            _write_text_stream._code_block_buffer = _code_block_buffer" + NL)
lines.append(b"        elif stripped.startswith('" + dot + b"') and (len(stripped) > 3 and stripped[3] in (chr(32), chr(9))):" + NL)
lines.append(b"            _write_text(stdout, f'{BLUE}{line}{RESET}')" + NL)
lines.append(b"        else:" + NL)
lines.append(b"            _write_text(stdout, line)" + NL)
lines.append(b"    if not text.endswith(chr(10)):" + NL)
lines.append(b"        stdout.flush()" + NL)

new_func_bytes = b"".join(lines)

combined = original_write_text + new_func_bytes
data = data[:write_text_start] + combined + data[prompter_start + len(b'class TuiPermissionPrompter:' + CRLF):]

# 3. Update text_delta handler
old = b'_write_text(stdout, event.text)'
new = b'_write_text_stream(stdout, event.text)'
if old in data:
    data = data.replace(old, new, 1)
    print("text_delta updated")
else:
    print("text_delta not found")
    sys.exit(1)

with open(fp, "wb") as f:
    f.write(data)
print("DONE")
