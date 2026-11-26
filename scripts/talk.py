#!/usr/bin/env python3
# Copyright 2026 The p2-11 Authors. All rights reserved.
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""talk.py holds a talk with what is on a pack, on the board and in SimH.

The talk is the one of rk11/host_test.go, which that test holds with the
machine where it runs under Go: what is waited for, and what is typed when it
has come. This script loads the program onto the board, which begins with the
packs that are RK0.DSK and on on its card, and types what the talk says when
the console has said what the talk waits for. It has the PDP-11/40 of SimH do
the same with copies of the packs, and compares what the two consoles have
said.

The packs are no part of the repository, and neither is SimH, which
scripts/tools.sh fetches and builds. A pack on the card is written to by a
talk that writes, and is after it what the copy is that SimH has written to.

Usage: scripts/talk.py [-talk NAME] [-simh PDP11] [-pack FILE]... [-port PORT] [-o DIR] [BINARY]

	-talk NAME   which talk of rk11/host_test.go to hold: rt11 (the default);
	             v6, whose pack is guest/UNIX0.DSK; or pascal, whose packs
	             are guest/RK0.DSK and guest/PASCAL.DSK, which
	             scripts/pascal.py makes
	-simh PDP11  the SimH binary (default $SIMH, or tools/simh/BIN/pdp11)
	-pack FILE   a pack SimH begins with, in drive 0 and then 1 and on if
	             there are more (default what the talk wants); the board
	             begins with RK0.DSK and on on its card, which
	             scripts/card.py puts there
	-port PORT   where the board is (default /dev/ttyUSB0)
	-o DIR       where to leave what the two have said, board.txt and
	             simh.txt, and the packs as SimH has left them, simh.dsk
	             and simh1.dsk and on

The binary is p2-11.binary unless one is named. It is what "ogo build" makes.
"""

import argparse
import ast
import os
import re
import select
import shutil
import subprocess
import sys
import tempfile
import time

PACK = 4872 * 512
PATIENCE = {'pascal': 400}  # seconds, for all of the talk, if not 150
PACKS = {'v6': ['guest/UNIX0.DSK'], 'pascal': ['guest/RK0.DSK', 'guest/PASCAL.DSK']}
PAUSE = 0.25  # seconds between what is waited for and what is typed, as a person leaves


def talk(source, name):
    """Answer the lines of the talk of that name in the Go source: what is
    waited for, and what is typed."""
    text = open(source).read()
    m = re.search(r'^var %s = \[\]line\{\n(.*?)^\}' % name, text, re.M | re.S)
    if not m:
        sys.exit('talk.py: %s: no talk %s there' % (source, name))
    string = r'"(?:[^"\\]|\\.)*"'
    lines = re.findall(r'\{(%s), (%s)\}' % (string, string), m.group(1))
    return [(ast.literal_eval(cue), ast.literal_eval(typed)) for cue, typed in lines]


def quoted(s):
    return '"%s"' % s.replace('\\', '\\\\').replace('\r', '\\r').replace('\n', '\\n').replace('"', '\\"')


def simh(binary, packs, lines, tmp):
    """Answer what the console of SimH has said, and the packs as they are
    left."""
    images = []
    for i, pack in enumerate(packs):
        images.append(os.path.join(tmp, 'rk%d.dsk' % i))
        shutil.copy(pack, images[i])
        os.chmod(images[i], 0o600)
    ini = ['set cpu 11/40', 'set cpu 256K', 'set cpu fis']  # 248 KB, all an 11/40 can have, and its FIS
    for dev in 'rha ptr ptp lpt dz rl hk rx rp rq tm tq rom'.split():
        ini.append('set %s disabled' % dev)
    for n in range(len(packs), 8):
        ini.append('set rk%d disabled' % n)
    for i, image in enumerate(images):
        ini.append('attach rk%d %s' % (i, image))
    for cue, typed in lines:
        then = 'send %s; go' % quoted(typed) if typed else 'echo #END; exit'
        ini.append('expect %s %s' % (quoted(cue), then))
    ini += ['echo #START', 'boot rk0', 'exit']
    path = os.path.join(tmp, 'talk.ini')
    with open(path, 'w') as f:
        f.write('\n'.join(ini) + '\n')
    try:
        out = subprocess.run([binary, path], capture_output=True, timeout=180).stdout
    except subprocess.TimeoutExpired:
        sys.exit('talk.py: SimH did not come to an end')
    except OSError as e:
        sys.exit('talk.py: %s: %s; scripts/tools.sh builds it' % (binary, e.strerror))
    if b'#START\n' not in out or b'#END' not in out:
        sys.exit('talk.py: SimH said\n%s' % out[-2000:].decode(errors='replace'))

    # SimH says what it does when something has come that it waited for, and
    # says it where the console is.
    out = re.sub(re.escape(path.encode()) + rb'-\d+> [^\n]*\n', b'', out)
    said = out.split(b'#START\n', 1)[1].split(b'#END', 1)[0]
    left = []
    for image in images:
        with open(image, 'rb') as f:
            left.append(f.read()[:PACK])
    return bytes(b & 0x7f for b in said), left


def board(binary, port, lines, patience):
    """Answer what the board has said, from when it was loaded."""
    if subprocess.run(['fuser', '-s', port]).returncode == 0:
        sys.exit('talk.py: %s is busy' % port)
    p = subprocess.Popen(['ogo', 'loadp2', '-t', '-NOEOF', '-p', port, '-b', '230400', binary],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
    said = b''
    at = 0
    end = time.time() + patience
    try:
        for cue, typed in lines:
            while True:
                i = said.find(cue.encode(), at)
                if i >= 0:
                    at = i + len(cue)
                    break
                if time.time() > end:
                    print('talk.py: waiting for %r' % cue)
                    return said
                if select.select([p.stdout], [], [], 1)[0]:
                    b = os.read(p.stdout.fileno(), 4096)
                    if not b:
                        print('talk.py: the loader has come to an end')
                        return said
                    # What gives a slow terminal time is left out, as SimH
                    # leaves it out. The rest is compared as it came, the
                    # eighth bit with it: a terminal shows what it is sent.
                    said += b.replace(b'\0', b'')
            # Not at once: a program that has just prompted may still be
            # setting up its terminal, and what comes before that is flushed.
            time.sleep(PAUSE)
            p.stdin.write(typed.encode())
            p.stdin.flush()
    finally:
        # The loader is not left with the port.
        try:
            p.stdin.write(b'\x1d')
            p.stdin.flush()
            p.wait(timeout=10)
        except (OSError, subprocess.TimeoutExpired):
            p.kill()
            p.wait()
    return said


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('-simh', default=os.environ.get('SIMH', 'tools/simh/BIN/pdp11'))
    p.add_argument('-talk', default='rt11')
    p.add_argument('-pack', action='append')
    p.add_argument('-port', default='/dev/ttyUSB0')
    p.add_argument('-o')
    p.add_argument('-h', '--help', action='store_true')
    p.add_argument('binary', nargs='?', default='p2-11.binary')
    args = p.parse_args()
    if args.help:
        print(__doc__)
        return
    root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    lines = talk(os.path.join(root, 'rk11', 'host_test.go'), args.talk)
    packs = args.pack or PACKS.get(args.talk, ['guest/RK0.DSK'])
    for pack in packs:
        if not os.path.exists(pack) or os.path.getsize(pack) != PACK:
            sys.exit('talk.py: %s is no pack of %d bytes' % (pack, PACK))
    with tempfile.TemporaryDirectory() as tmp:
        there, left = simh(args.simh, packs, lines, tmp)
    began = time.time()
    all_of_it = board(args.binary, args.port, lines, PATIENCE.get(args.talk, 150))
    took = time.time() - began

    # What the program says before the machine begins is not the machine's:
    # the board's transcript is taken from where what SimH said first begins
    # in it, which is what came before the first cue, or the cue itself when
    # nothing did.
    first = lines[0][0].encode()
    begin = there[:there.find(first)] if first in there else there
    i = all_of_it.find(begin[:16] if begin else first)
    here = all_of_it[i:] if i >= 0 else all_of_it
    if args.o:
        os.makedirs(args.o, exist_ok=True)
        files = [('board.txt', all_of_it), ('simh.txt', there)]
        files += [('simh%s.dsk' % (i or ''), pack) for i, pack in enumerate(left)]
        for name, data in files:
            with open(os.path.join(args.o, name), 'wb') as f:
                f.write(data)
    if here == there:
        print('%d lines of talk in %.0f s, and the board has said what SimH has: %d bytes' %
              (len(lines), took, len(here)))
        return
    i = 0
    while i < min(len(here), len(there)) and here[i] == there[i]:
        i += 1
    print('the board has said %d bytes and SimH %d, which differ at %d' % (len(here), len(there), i))
    print('the board: %r' % here[max(0, i - 60):i + 60])
    print('SimH:      %r' % there[max(0, i - 60):i + 60])
    sys.exit(1)


if __name__ == '__main__':
    main()
