#!/usr/bin/env python3
"""Convert an X11 XWD dump (plain or gzip) to PNG with the standard library only.

Create the dump inside the guest with: xwd -root -silent -out shot.xwd
Supports ZPixmap 24/32 bpp images with byte-aligned RGB masks (what X servers return
for -root), in either byte order. Anything else fails instead of producing wrong colours.
usage: xwd2png.py IN.xwd[.gz] OUT.png
"""
import gzip, struct, sys, zlib


def chunk(tag, body):
    return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag + body) & 0xffffffff)


def channel_offset(mask, step, msb):
    shift = (mask & -mask).bit_length() - 1
    if mask >> shift != 0xff or shift % 8:
        raise SystemExit('unsupported colour mask 0x%x' % mask)
    return step - 1 - shift // 8 if msb else shift // 8


def convert(src, dst):
    data = open(src, 'rb').read()
    if data[:2] == b'\x1f\x8b':
        data = gzip.decompress(data)
    if len(data) < 100:
        raise SystemExit('xwd too short')
    for endian in '>', '<':
        h = struct.unpack(endian + '25I', data[:100])
        if h[1] == 7 and 100 <= h[0] <= 4096:
            break
    else:
        raise SystemExit('not an XWD v7 file')
    hdr_size, pix_fmt, w, height, byte_order, bpp, stride = h[0], h[2], h[4], h[5], h[7], h[11], h[12]
    rmask, gmask, bmask, ncolors = h[14], h[15], h[16], h[19]
    if pix_fmt != 2 or bpp not in (24, 32):
        raise SystemExit('unsupported XWD: pixmap_format=%d bits_per_pixel=%d' % (pix_fmt, bpp))
    step, msb = bpp // 8, byte_order == 1
    ri, gi, bi = (channel_offset(m, step, msb) for m in (rmask, gmask, bmask))
    off = hdr_size + ncolors * 12
    if stride < w * step or len(data) < off + stride * height:
        raise SystemExit('XWD truncated or bad stride')
    raw = bytearray()
    for y in range(height):
        row = data[off + y * stride: off + y * stride + w * step]
        out = bytearray(w * 3)
        out[0::3], out[1::3], out[2::3] = row[ri::step], row[gi::step], row[bi::step]
        raw += b'\x00' + out
    png = (b'\x89PNG\r\n\x1a\n'
           + chunk(b'IHDR', struct.pack('>IIBBBBB', w, height, 8, 2, 0, 0, 0))
           + chunk(b'IDAT', zlib.compress(bytes(raw), 6))
           + chunk(b'IEND', b''))
    with open(dst, 'wb') as f:
        f.write(png)
    print('wrote %s (%dx%d)' % (dst, w, height))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    convert(sys.argv[1], sys.argv[2])
