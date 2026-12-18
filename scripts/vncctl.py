#!/usr/bin/env python3
"""Keyboard and mouse input for a VMware Workstation built-in VNC console.

Enable it in the VM's .vmx while the VM is powered off, then power the VM on:
    RemoteDisplay.vnc.enabled = "TRUE"
    RemoteDisplay.vnc.port = "<port>"
When finished, remove those lines and restart the VM. The console has no password,
so keep the port on loopback or a trusted network for as short a time as possible.

usage: VNC_HOST=<host> VNC_PORT=<port> vncctl.py info | key NAME | type-stdin | click X Y | ctrl-a | wait MS
type-stdin reads the text from stdin; use printf '%s' so that no Enter is typed at the end.
Only RFB security type None is supported.
"""
import os, socket, struct, sys, time

KEYS = {
    'enter': 0xff0d, 'return': 0xff0d, 'backspace': 0xff08, 'tab': 0xff09, 'esc': 0xff1b,
    'space': 0x20, 'left': 0xff51, 'up': 0xff52, 'right': 0xff53, 'down': 0xff54,
    'delete': 0xffff, 'home': 0xff50, 'end': 0xff57,
    'shift': 0xffe1, 'ctrl': 0xffe3, 'alt': 0xffe9,
}
for i in range(1, 13):
    KEYS['f%d' % i] = 0xffbe + i - 1
SHIFTED = {'!': '1', '@': '2', '#': '3', '$': '4', '%': '5', '^': '6', '&': '7', '*': '8', '(': '9', ')': '0',
           '_': '-', '+': '=', '{': '[', '}': ']', '|': '\\', ':': ';', '"': "'", '<': ',', '>': '.', '?': '/', '~': '`'}


class VNC:
    def __init__(self, host, port):
        self.s = socket.create_connection((host, port), timeout=8)
        self.s.settimeout(8)
        if not self._read(12).startswith(b'RFB '):
            raise RuntimeError('not an RFB server')
        self.s.sendall(b'RFB 003.008\n')
        types = self._read(self._read(1)[0])
        if 1 not in types:
            raise RuntimeError('only security type None is supported, server offers %r' % list(types))
        self.s.sendall(bytes([1, 1]))  # choose None, then ClientInit (shared)
        self.width, self.height = struct.unpack('!HH', self._read(4))
        self._read(16)  # server pixel format, unused
        self.name = self._read(struct.unpack('!I', self._read(4))[0]).decode('utf-8', 'replace')

    def _read(self, n):
        out = b''
        while len(out) < n:
            b = self.s.recv(n - len(out))
            if not b:
                raise EOFError('VNC connection closed')
            out += b
        return out

    def key(self, sym, down=True):
        self.s.sendall(bytes([4, 1 if down else 0, 0, 0]) + struct.pack('!I', sym))

    def press(self, sym, delay=0.05):
        self.key(sym, True)
        time.sleep(delay)
        self.key(sym, False)

    def pointer(self, x, y, mask):
        self.s.sendall(bytes([5, mask]) + struct.pack('!HH', int(x), int(y)))

    def click(self, x, y, button=1):
        mask = {1: 1, 2: 2, 3: 4}[button]
        self.pointer(x, y, 0)
        time.sleep(0.05)
        self.pointer(x, y, mask)
        time.sleep(0.08)
        self.pointer(x, y, 0)

    def ctrl_a(self):
        self.key(KEYS['ctrl'], True)
        time.sleep(0.04)
        self.press(ord('a'), 0.04)
        self.key(KEYS['ctrl'], False)

    def type_text(self, text, delay=0.04):
        # VMware's server does not turn capitals into Shift+letter, so hold Shift explicitly.
        for ch in text:
            o = ord(ch)
            if 'A' <= ch <= 'Z' or ch in SHIFTED:
                self.key(KEYS['shift'], True)
                time.sleep(delay)
                self.press(ord(ch.lower()) if 'A' <= ch <= 'Z' else ord(SHIFTED[ch]), delay)
                self.key(KEYS['shift'], False)
            elif 0x20 <= o <= 0x7e:
                self.press(o, delay)
            elif ch == '\n':
                self.press(KEYS['enter'], delay)
            else:
                raise ValueError('unsupported character %r' % ch)
            time.sleep(delay)

    def close(self):
        self.s.close()


def connect():
    host, port = os.environ.get('VNC_HOST'), os.environ.get('VNC_PORT')
    if not host or not port:
        sys.exit('set VNC_HOST and VNC_PORT (the RemoteDisplay.vnc.port value in the .vmx)')
    return VNC(host, int(port))


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    cmd, args = sys.argv[1], sys.argv[2:]
    v = connect()
    try:
        if cmd == 'info':
            print('vnc %dx%d %s' % (v.width, v.height, v.name))
        elif cmd == 'key':
            v.press(KEYS[args[0].lower()])
        elif cmd == 'type-stdin':
            v.type_text(sys.stdin.read())
        elif cmd == 'click':
            v.click(int(args[0]), int(args[1]))
        elif cmd == 'ctrl-a':
            v.ctrl_a()
        elif cmd == 'wait':
            time.sleep(int(args[0]) / 1000)
        else:
            sys.exit(__doc__)
    finally:
        v.close()


if __name__ == '__main__':
    main()
