import os, shutil, socket, struct, subprocess, sys, threading, gzip, zlib, tempfile

sys.dont_write_bytecode = True
SCRIPTS = os.environ.get('VMCTL_SCRIPTS', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'scripts'))
sys.path.insert(0, SCRIPTS)
import xwd2png  # noqa: E402

failures = []


def check(name, cond, detail=''):
    print(('PASS ' if cond else 'FAIL ') + name + ('' if cond else ' ' + detail))
    if not cond:
        failures.append(name)


# ---------- XWD -> PNG ----------

def make_xwd(w, h, rgb, msb=False, bpp=32, stride=None, masks=(0xff0000, 0xff00, 0xff)):
    step = bpp // 8
    stride = stride or w * step
    hdr = struct.pack('>25I', 100, 7, 2, 24, w, h, 0, 1 if msb else 0, 32, 0, 32, bpp, stride,
                      4, masks[0], masks[1], masks[2], 8, 256, 0, w, h, 0, 0, 0)
    body = bytearray()
    for y in range(h):
        row = bytearray(stride)
        for x in range(w):
            r, g, b = rgb[y * w + x]
            if bpp == 32:
                px = [0, r, g, b] if msb else [b, g, r, 0]
            else:
                px = [r, g, b] if msb else [b, g, r]
            row[x * step:(x + 1) * step] = bytes(px)
        body += row
    return hdr + bytes(body)


def decode_png(png):
    assert png[:8] == b'\x89PNG\r\n\x1a\n', 'bad signature'
    pos, idat, w, h = 8, b'', None, None
    while pos < len(png):
        ln = struct.unpack('>I', png[pos:pos + 4])[0]
        tag, body = png[pos + 4:pos + 8], png[pos + 8:pos + 8 + ln]
        crc = struct.unpack('>I', png[pos + 8 + ln:pos + 12 + ln])[0]
        assert crc == zlib.crc32(tag + body) & 0xffffffff, 'bad CRC in ' + tag.decode()
        if tag == b'IHDR':
            w, h, bd, ct = struct.unpack('>IIBB', body[:10])
            assert (bd, ct) == (8, 2), 'expected 8-bit RGB'
        elif tag == b'IDAT':
            idat += body
        pos += 12 + ln
    raw, stride = zlib.decompress(idat), w * 3 + 1
    px = []
    for y in range(h):
        assert raw[y * stride] == 0, 'expected filter type 0'
        line = raw[y * stride + 1:(y + 1) * stride]
        px += [tuple(line[3 * x:3 * x + 3]) for x in range(w)]
    return w, h, px


def pixels(n):
    return [((i * 37) & 255, (i * 91 + 13) & 255, (i * 17 + 200) & 255) for i in range(n)]


tmp = tempfile.mkdtemp(prefix='xwdtest-')
cases = [
    ('LSB 32bpp', dict(w=5, h=3, msb=False, bpp=32)),
    ('MSB 32bpp', dict(w=5, h=3, msb=True, bpp=32)),
    ('LSB 24bpp padded stride', dict(w=5, h=3, msb=False, bpp=24, stride=16)),
    ('MSB 24bpp padded stride', dict(w=5, h=3, msb=True, bpp=24, stride=16)),
]
for name, kw in cases:
    rgb = pixels(kw['w'] * kw['h'])
    src = os.path.join(tmp, name.replace(' ', '_') + '.xwd')
    dst = src[:-4] + '.png'
    with open(src, 'wb') as f:
        f.write(make_xwd(rgb=rgb, **kw))
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'xwd2png.py'), src, dst], capture_output=True, text=True)
    ok = r.returncode == 0
    if ok:
        w, h, got = decode_png(open(dst, 'rb').read())
        ok = (w, h) == (kw['w'], kw['h']) and got == rgb
        detail = 'size %dx%d mismatch or pixels differ' % (w, h) if not ok else ''
    else:
        detail = r.stderr
    check('xwd2png ' + name, ok, detail)

gz = os.path.join(tmp, 'gz.xwd.gz')
rgb = pixels(15)
with gzip.open(gz, 'wb') as f:
    f.write(make_xwd(5, 3, rgb))
dst = os.path.join(tmp, 'gz.png')
r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'xwd2png.py'), gz, dst], capture_output=True, text=True)
check('xwd2png gzip input', r.returncode == 0 and decode_png(open(dst, 'rb').read())[2] == rgb, r.stderr)

bad = os.path.join(tmp, 'bpp16.xwd')
with open(bad, 'wb') as f:
    f.write(make_xwd(5, 3, pixels(15), bpp=16, stride=10))
r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'xwd2png.py'), bad, bad + '.png'], capture_output=True, text=True)
check('xwd2png rejects 16bpp loudly', r.returncode != 0 and 'unsupported XWD' in r.stderr, r.stdout + r.stderr)

badmask = os.path.join(tmp, 'mask.xwd')
with open(badmask, 'wb') as f:
    f.write(make_xwd(5, 3, pixels(15), masks=(0xf800, 0x7e0, 0x1f), bpp=32))
r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'xwd2png.py'), badmask, badmask + '.png'], capture_output=True, text=True)
check('xwd2png rejects non-8-bit masks loudly', r.returncode != 0 and 'unsupported colour mask' in r.stderr, r.stdout + r.stderr)

r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'xwd2png.py')], capture_output=True, text=True)
check('xwd2png usage', r.returncode != 0 and 'usage' in r.stderr, r.stdout + r.stderr)


# ---------- vncctl against a fake RFB server (security type None, no SecurityResult) ----------

def recv_exact(conn, n):
    out = b''
    while len(out) < n:
        b = conn.recv(n - len(out))
        if not b:
            raise EOFError
        out += b
    return out


def fake_server(name, offer=(1,)):
    srv = socket.socket()
    srv.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    srv.bind(('127.0.0.1', 0))
    srv.listen(1)
    port = srv.getsockname()[1]
    events = []

    def run():
        conn, _ = srv.accept()
        conn.settimeout(10)
        try:
            conn.sendall(b'RFB 003.008\n')
            recv_exact(conn, 12)
            conn.sendall(bytes([len(offer)]) + bytes(offer))
            if 1 in offer:
                recv_exact(conn, 1)
                recv_exact(conn, 1)  # ClientInit
                conn.sendall(struct.pack('!HH', 800, 600) + bytes(16) + struct.pack('!I', len(name)) + name)
                while True:
                    t = conn.recv(1)
                    if not t:
                        break
                    if t[0] == 4:
                        b = recv_exact(conn, 7)
                        events.append(('key', b[0], struct.unpack('!I', b[3:7])[0]))
                    elif t[0] == 5:
                        b = recv_exact(conn, 5)
                        events.append(('ptr', b[0], struct.unpack('!HH', b[1:5])))
                    else:
                        break
        except (EOFError, OSError):
            pass
        finally:
            conn.close()
            srv.close()

    th = threading.Thread(target=run, daemon=True)
    th.start()
    return port, events, th


def run_vnc(args, stdin=b'', name=b'fake-vm', offer=(1,)):
    port, events, th = fake_server(name, offer)
    env = dict(os.environ, VNC_HOST='127.0.0.1', VNC_PORT=str(port))
    r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'vncctl.py')] + args, input=stdin,
                       capture_output=True, env=env, timeout=60)
    th.join(10)
    return r, events


r, _ = run_vnc(['info'], name=b'Ubuntu VM')
check('vnc info prints geometry and name', r.returncode == 0 and r.stdout.decode().strip() == 'vnc 800x600 Ubuntu VM', r.stdout + r.stderr)

r, ev = run_vnc(['type-stdin'], stdin=b'Ab!')
want = [('key', 1, 0xffe1), ('key', 1, 0x61), ('key', 0, 0x61), ('key', 0, 0xffe1),
        ('key', 1, 0x62), ('key', 0, 0x62),
        ('key', 1, 0xffe1), ('key', 1, 0x31), ('key', 0, 0x31), ('key', 0, 0xffe1)]
check('vnc type-stdin shifts capitals and shifted symbols', r.returncode == 0 and ev == want,
      '%s\n%s\n%s' % (r.stderr.decode(), ev, want))

r, ev = run_vnc(['key', 'enter'])
check('vnc key enter', r.returncode == 0 and ev == [('key', 1, 0xff0d), ('key', 0, 0xff0d)], str(ev))

r, ev = run_vnc(['click', '10', '20'])
check('vnc click sends move, press, release', r.returncode == 0 and ev == [
    ('ptr', 0, (10, 20)), ('ptr', 1, (10, 20)), ('ptr', 0, (10, 20))], str(ev))

r, ev = run_vnc(['info'], offer=(2,))
check('vnc refuses servers without security type None', r.returncode != 0 and b'security type None' in r.stderr, r.stderr.decode())

env = {k: v for k, v in os.environ.items() if k not in ('VNC_HOST', 'VNC_PORT')}
r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'vncctl.py'), 'info'], capture_output=True, env=env, timeout=30)
check('vnc needs VNC_HOST and VNC_PORT', r.returncode != 0 and b'set VNC_HOST' in r.stderr, r.stderr.decode())

r = subprocess.run([sys.executable, os.path.join(SCRIPTS, 'vncctl.py')], capture_output=True, timeout=30)
check('vncctl usage without arguments', r.returncode != 0 and b'usage:' in r.stdout + r.stderr, r.stdout.decode() + r.stderr.decode())

shutil.rmtree(tmp, ignore_errors=True)
print('FAILURES: %d' % len(failures))
sys.exit(1 if failures else 0)
