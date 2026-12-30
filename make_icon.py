"""Generate the My Path dark blue and red geometric app icon."""
from pathlib import Path
import struct, zlib

def png(size):
    rows=[]
    for y in range(size):
        row=bytearray([0])
        for x in range(size):
            # Dark charcoal rounded-square field.
            inside=(8<=x<size-8 and 8<=y<size-8) or ((x-8)**2+(y-8)**2<=64) or ((x-size+9)**2+(y-8)**2<=64) or ((x-8)**2+(y-size+9)**2<=64) or ((x-size+9)**2+(y-size+9)**2<=64)
            color=(17,19,21,255) if inside else (0,0,0,0)
            # Three rising blue bars and a red endpoint form a restrained growth mark.
            if size*.25<=x<size*.39 and size*.57<=y<size*.75: color=(59,130,246,255)
            if size*.44<=x<size*.58 and size*.43<=y<size*.75: color=(59,130,246,255)
            if size*.63<=x<size*.77 and size*.29<=y<size*.75: color=(59,130,246,255)
            if size*.68<=x<size*.82 and size*.20<=y<size*.34: color=(239,68,68,255)
            row.extend(color)
        rows.append(bytes(row))
    def chunk(kind,data): return struct.pack(">I",len(data))+kind+data+struct.pack(">I",zlib.crc32(kind+data)&0xffffffff)
    raw=b"".join(rows)
    return b"\x89PNG\r\n\x1a\n"+chunk(b"IHDR",struct.pack(">2I5B",size,size,8,6,0,0,0))+chunk(b"IDAT",zlib.compress(raw,9))+chunk(b"IEND",b"")

root=Path(__file__).parent/"web"
image=png(256)
(root/"icon.png").write_bytes(image)
# ICO directory containing a 256px PNG image.
header=struct.pack("<HHH",0,1,1)
entry=struct.pack("<BBBBHHII",0,0,0,0,1,32,len(image),22)
(root/"icon.ico").write_bytes(header+entry+image)
