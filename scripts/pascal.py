#!/usr/bin/env python3
# Copyright 2026 The p2-11 Authors. All rights reserved.
# Use of this source code is governed by a BSD-style
# license that can be found in the LICENSE file.

"""pascal.py makes the pack that NBS Pascal is built and compiled on.

NBS Pascal for RT-11 is DECUS 11-854, version 1.6iec of 1986, by Earl Chew,
of the compiler of the National Bureau of Standards, which is in the public
domain. Its kit is not in the repository: ibiblio has it, unpacked, at
https://www.ibiblio.org/pub/academic/computer-science/history/pdp-11/rt/decus11/110854/
and PASCAL.md says how to fetch it.

The pack is an RT-11 volume of an RK05 for drive 1, beside RT-11 V4 in drive
0. It holds the compiler's two passes, compiled, the sources of its runtime
library, the kit's programs, the programs named on the command line, and
command files: BUILD.COM, which builds the library and links the passes, and
for each program one that compiles, links and runs it. The kit's way of
building is for RT-11 V5; what BUILD.COM does differently for V4 is said in
it.

Usage: scripts/pascal.py [-kit DIR] [-o PACK] [PROGRAM.pas[=ARGUMENTS]...]

	-kit DIR   the kit, as ibiblio has it (default guest/nbs110854/110854)
	-o PACK    the pack to make (default guest/PASCAL.DSK)

A program given as FILE=ARGUMENTS is run with those arguments, which it asks
for when it starts; the kit's maze, for one, wants an output file, a height
and a width. The programs of pascal/ and the kit's maze are the default.
"""

import argparse
import glob
import os
import struct
import sys

BLOCK = 512
PACK_BLOCKS = 4872  # an RK05's, which the file has
VOLUME = 4800  # what RT-11's handler for the RK05 has of them
SEGMENTS = 16  # what RT-11's INIT gives an RK05
FIRST = 6  # the directory's first block
PER_SEGMENT = 36  # entries in a segment, of the 72 there is room for, for RT-11 to add to

R50 = ' ABCDEFGHIJKLMNOPQRSTUVWXYZ$.%0123456789'

# What the kit's runtime library is made of, in the order of the kit's
# COMAND/PASLIB.COM and COMAND/EXTENS.COM, and the sources each module is
# assembled from after PASLIB.MAC, the definitions, for those of the library
# proper. PASVIR is for virtual jobs, which RT-11's SJ monitor has not, and
# its .PSECT has an attribute V4's MACRO has not; PVAL calls .PVAL, which V4
# has not. Both are left out.
LIBRARY = ['PVARBL', 'PARCTA', 'PASSTK', 'PCHNF', 'PCHNG', 'PCSI', 'PDEVG', 'PERROR', 'PEXP',
           'PEXIT0', 'PEXIT1', 'PFBRK', 'PFCLOS', 'PFCMP', 'PFGET', 'PFINIT', 'PFISC', 'PFLOAT',
           'PFOPEN', 'PFPAD', 'PFPINI', 'PFPUT', 'PFRAC', 'PFSEEK', 'PGTLN', 'PHGET', 'PHMARK',
           'PHNEW', 'PHRLS', 'PFIGET', 'PINIT0', 'PINIT1', 'PINT', 'PLN', 'PMGET', 'PRCHAR',
           'PREOLN', 'PRINTG', 'PROFIL', 'PROUND', 'PRREAL', 'PRSTRG', 'PRUND', 'PSGN', 'PSINCO',
           'PSLMT', 'PSPCE', 'PSQRT', 'PTRACE', 'PTRAP', 'PWBOOL', 'PWCHAR', 'PWEOLN', 'PWEXP',
           'PWINTG', 'PWOCTL', 'PWPAGE', 'PWREAL', 'PWSTRG']
SHARED = {'PINIT0': 'PINIT', 'PINIT1': 'PINIT'}  # a source two modules are made of
EXTENSIONS = ['ADDRES', 'ALLMEM', 'CHAIN', 'CHAINE', 'COMPAR', 'CONCAT', 'DATE', 'DATES', 'DELETE',
              'ERROR', 'GTLIN', 'GVAL', 'IAND', 'INOT', 'INSERT', 'IOR', 'ISDIGT', 'ISLWR',
              'ISUPR', 'ITOS', 'IXOR', 'JSW', 'JSWRST', 'JSWSET', 'LEFT', 'LENGTH', 'LWRCAS',
              'MATCH', 'PAD', 'PADLFT', 'PADRIG', 'PEEK', 'PEEKB', 'POKE', 'POKEB', 'POSITI',
              'R50TOS', 'RERUN', 'RIGHT', 'RND', 'SCCA', 'SETCMD', 'STOI', 'STOR50', 'SUBSTR',
              'TIME', 'TRIM', 'TRIMRI', 'TRMLFT', 'UPRCAS', 'VERIFY', 'VERSIO']

# The kit's programs that go onto the pack, from its directories of them.
PROGRAMS = ('miscel', 'utes', 'typo')

# The kit's maze, which the pack has a command file for besides the programs
# of pascal/: a maze of 8 by 20 on the terminal, and its way through.
MAZE = 'maze.pas=- TT: 8 20 1 1 1'


def rad50(s):
    """The words that the name s, of three characters a word, is in."""
    s = s.ljust((len(s) + 2) // 3 * 3)
    return [R50.index(s[i]) * 1600 + R50.index(s[i + 1]) * 40 + R50.index(s[i + 2])
            for i in range(0, len(s), 3)]


def text(lines):
    """A text file of RT-11's, of the lines."""
    return ''.join(l + '\r\n' for l in lines).encode('ascii')


def volume(files):
    """An RT-11 volume of an RK05 that holds the files, a list of names and
    contents, one after another from the first block after the directory. It
    is what RT-11 V4's INIT makes, but for the boot block, which is left empty,
    the pack being for drive 1."""
    disk = bytearray(PACK_BLOCKS * BLOCK)
    home = bytearray(BLOCK)
    struct.pack_into('<HHH', home, 0o722, 1, FIRST, rad50('V3A')[0])
    home[0o730:0o774] = b'RT11A       ' + b' ' * 12 + b'DECRT11A    '
    disk[BLOCK:2 * BLOCK] = home

    entries = []
    at = FIRST + 2 * SEGMENTS
    for name, data in files:
        base, ext = name.split('.')
        n = (len(data) + BLOCK - 1) // BLOCK
        disk[at * BLOCK:at * BLOCK + len(data)] = data
        entries.append((0o2000, rad50(base.ljust(6)) + rad50(ext), n))
        at += n
    if at > VOLUME:
        sys.exit('pascal.py: the files want %d blocks of %d' % (at, VOLUME))
    entries.append((0o1000, [0, 0, 0], VOLUME - at))

    segments = [entries[i:i + PER_SEGMENT] for i in range(0, len(entries), PER_SEGMENT)]
    if len(segments) > SEGMENTS:
        sys.exit('pascal.py: %d files are more than the directory holds' % len(files))
    start = FIRST + 2 * SEGMENTS
    for i, seg in enumerate(segments):
        words = [SEGMENTS, i + 2 if i + 1 < len(segments) else 0, len(segments), 0, start]
        for status, name, n in seg:
            words += [status] + name + [n, 0, 0]
            start += n
        words.append(0o4000)
        at = (FIRST + 2 * i) * BLOCK
        struct.pack_into('<%dH' % len(words), disk, at, *words)
    return disk


def kit_file(kit, *path):
    with open(os.path.join(kit, *path), 'rb') as f:
        return f.read()


def main():
    p = argparse.ArgumentParser(add_help=False)
    p.add_argument('-kit', default='guest/nbs110854/110854')
    p.add_argument('-o', default='guest/PASCAL.DSK')
    p.add_argument('-h', '--help', action='store_true')
    p.add_argument('programs', nargs='*')
    args = p.parse_args()
    if args.help:
        print(__doc__)
        return
    programs = args.programs or sorted(glob.glob(os.path.join(os.path.dirname(__file__), '..', 'pascal', '*.pas'))) + [MAZE]
    if not os.path.isdir(args.kit):
        sys.exit('pascal.py: no kit at %s; PASCAL.md says where it is' % args.kit)

    files = []
    names = set()

    def add(name, data):
        if name in names:
            sys.exit('pascal.py: two files are %s' % name)
        names.add(name)
        files.append((name, data))

    # BUILD.COM does what the kit's PASLIB.COM, EXTENS.COM, LIBBLD.COM and
    # COMPIL.LNK do, all on drive 1, with the monitor's MACRO and LIBRARY
    # commands where those run the programs: a ^C in a command file ends it
    # under V4. Every source is assembled after GBL.MAC, because PFOPEN
    # calls P.FBRK, which it does not declare, and V4's MACRO does not take
    # what is not defined for global.
    build = ['ASSIGN RK1 DK']
    for m in LIBRARY:
        srcs = ['PASLIB', m] + ([SHARED[m]] if m in SHARED else [])
        if m == 'PVARBL':
            srcs = [m]
        build.append('MACRO/OBJECT:%s %s' % (m, '+'.join(['GBL'] + srcs)))
    for m in EXTENSIONS:
        build.append('MACRO/OBJECT:%s GBL+%s' % (m, m))
    modules = [m for m in LIBRARY if m != 'PASSTK'] + EXTENSIONS
    for i in range(0, len(modules), 5):
        build.append('LIBRARY/%s PASLIB %s' % ('CREATE' if i == 0 else 'INSERT', ','.join(modules[i:i + 5])))
    build += ['LINK/BOTTOM:3400/EXECUTE:PASS1 PASS1,PASLIB',
              'LINK/BOTTOM:2400/EXECUTE:PASS2 PASS2,PASLIB']
    add('BUILD.COM', text(build))
    add('GBL.MAC', text(['\t.ENABL\tGBL']))

    # PASCAL.COM is what a session wants once RT-11 has begun: drive 1 the
    # one files are on, and the monitor's file service kept where it is,
    # which a small program has otherwise no room to move it out of the way
    # of and stops: "?PASCAL-F-No place to swap USR".
    add('PASCAL.COM', text(['ASSIGN RK1 DK', 'SET USR NOSWAP']))

    for m in LIBRARY + ['PASLIB']:
        add(m + '.MAC', kit_file(args.kit, 'paslib', m.lower() + '.mac'))
    add('PINIT.MAC', kit_file(args.kit, 'paslib', 'pinit.mac'))
    for m in EXTENSIONS:
        add(m + '.MAC', kit_file(args.kit, 'extens', m.lower() + '.mac'))
    for f in ('pass1.obj', 'pass2.obj'):
        add(f.upper(), kit_file(args.kit, f))
    for d in PROGRAMS:
        for f in sorted(os.listdir(os.path.join(args.kit, d))):
            if f.lower().endswith('.sav'):
                continue
            add(f.upper(), kit_file(args.kit, d, f))

    # A program's command file compiles it, with the pause after an error
    # turned off that PASS1 has on, which would wait for the terminal
    # instead; links it with room for a stack that recursion wants; and runs
    # it, which prompts with a dollar sign for its arguments unless PASS2 is
    # told not to have it prompt.
    for p in programs:
        p, _, arguments = p.partition('=')
        base = os.path.splitext(os.path.basename(p))[0].upper()
        if not 1 <= len(base) <= 6 or not all(c in R50[1:27] + R50[30:] for c in base):
            sys.exit('pascal.py: %s is no name RT-11 has' % base)
        if base + '.PAS' not in names:
            with open(p) as f:
                add(base + '.PAS', text(f.read().splitlines()))
        add(base + '.COM', text([
            'RUN PASS1', '-Z %s.PAS INT DAT %s.LST' % (base, base),
            'RUN PASS2', '-%s INT DAT %s.OBJ' % ('' if arguments else 'N', base),
            'LINK/BOTTOM:4000 %s,PASLIB' % base,
            'RUN %s' % base] + ([arguments] if arguments else [])))

    with open(args.o, 'wb') as f:
        f.write(volume(files))
    print('%s: %d files, %d blocks free of %d' %
          (args.o, len(files), VOLUME - FIRST - 2 * SEGMENTS -
           sum((len(d) + BLOCK - 1) // BLOCK for _, d in files), VOLUME))


if __name__ == '__main__':
    main()
