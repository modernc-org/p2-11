# Pascal on p2-11

p2-11 runs RT-11 V4, and RT-11 runs NBS Pascal: a Pascal compiler of the
1970s that turns a program into PDP-11 machine code, which then runs on the
emulated PDP-11/40 like any other RT-11 program. This page says, step by step,
how to get there from a P2 board and this repository.

```
.RUN HELLO
hello, world

.RUN ROOTS
  x     sqrt(x)   by Newton       ln(x)
  1    1.000000    1.000000    0.000000
  2    1.414214    1.414214    0.693147
  ...
 10    3.162278    3.162278    2.302585
```

## Which Pascal

NBS Pascal is the compiler of the US National Bureau of Standards. The version
here is 1.6iec of 1986, Earl Chew's port to RT-11 of version 1.6i, which DECUS,
the users' society of Digital Equipment Corporation, distributed as 11-854. Its
documentation says of it: "As a product of the U.S. government, it is in the
public domain, and should not be sold or otherwise used for profit."

It is not the "DECUS Pascal" of DECUS 11-346, the "Swedish Pascal" of LM
Ericsson, which an archive at
[pascal.hansotten.com](http://pascal.hansotten.com/px-descendants/pdp-11-pasca-compiler/)
has. That one runs under RSX-11 only, which p2-11 does not run, and its archive
has the compiler's source but not the compiler, which can only be compiled by
itself.

NBS Pascal's REAL arithmetic is done by the floating instruction set, FIS, an
option the PDP-11/40 had, the KE11-F. p2-11 has it since 2026-11-25. A program
without REALs needs none of it.

## What you need

- A P2 Edge module, P2-EC, with a PropPlug, as the [README](README.md) says,
  and `ogo`, OctoGo's compiler.
- An SD card of 4 to 32 GB (SDHC) with one FAT32 partition, as cards come.
- Python 3, and wget or curl, on the machine the board is plugged into.
- RT-11 V4, from SimH's software kits. RT-11 is DEC's and is not free
  software: the kit comes with the license it is distributed under. Read it,
  and decide whether it lets you do what you mean to.
- NBS Pascal's kit, from the PDP-11 archives at ibiblio.

Neither RT-11 nor NBS Pascal is in this repository, and neither will be. Both
go into `guest/`, which git ignores.

## 1. Fetch RT-11 and NBS Pascal

From the repository's directory:

```sh
mkdir -p guest/rt11v4 guest/nbs110854
curl -o guest/rt11swre.tar.Z http://simh.trailing-edge.com/kits/rt11swre.tar.Z
gzip -dc guest/rt11swre.tar.Z | tar -xf - -C guest/rt11v4
cp guest/rt11v4/Disks/rtv4_rk.dsk guest/RK0.DSK && chmod 644 guest/RK0.DSK
truncate -s 2494464 guest/RK0.DSK
(cd guest/nbs110854 && wget -q -r -np -nH --cut-dirs=7 -R 'index.html*' -e robots=off \
	https://www.ibiblio.org/pub/academic/computer-science/history/pdp-11/rt/decus11/110854/)
```

`guest/RK0.DSK` is RT-11's pack, made a whole RK05 of 2,494,464 bytes, which
is what the emulator's disk wants. `guest/nbs110854/110854/` is the kit, about
2 MB: the compiler's two passes compiled, `pass1.obj` and `pass2.obj`; the
sources of its runtime library, `paslib/` and `extens/`; programs written in
it, `miscel/`, `utes/` and `typo/`; and its documentation, `pasdoc/`, of which
`pasgui.doc` is the user's guide and `pasdoc.doc` what Earl Chew changed.

## 2. Make the Pascal pack

```sh
scripts/pascal.py
```

That makes `guest/PASCAL.DSK`, an RT-11 volume of an RK05 for the emulator's
drive 1. It holds:

- the kit's compiler, library sources and programs;
- `BUILD.COM`, which builds the compiler on the PDP-11, and `PASCAL.COM`,
  which a session wants before compiling;
- the programs of [pascal/](pascal), `HELLO.PAS`, `TOUR.PAS` and `ROOTS.PAS`,
  and a command file for each, and one for the kit's maze, `MAZE.COM`.

Programs of your own can go onto the pack too: `scripts/pascal.py hello.pas
mine.pas` makes a pack with `HELLO.PAS` and `MINE.PAS` and their command files
`HELLO.COM` and `MINE.COM`. A name must be one RT-11 has, six letters or
digits at most.

## 3. Put the packs on the card

On a card that has not had a file deleted, so that what is copied to it is in
one piece, as the emulator needs a pack to be:

```sh
cp guest/RK0.DSK /media/you/CARD/RK0.DSK
cp guest/PASCAL.DSK /media/you/CARD/RK1.DSK
sync
```

`/media/you/CARD` is wherever the card is mounted. The file names are what the
emulator looks for: `RK0.DSK` is drive 0, which it begins with, and `RK1.DSK`
drive 1. Put the card into the board's slot with the power off.

Once the files are on the card, either can be written again through the board,
the card staying in its slot: `scripts/card.py put guest/PASCAL.DSK RK1.DSK`
takes two minutes.

## 4. Begin RT-11

```sh
ogo run
```

builds the emulator, loads it onto the board and opens a terminal, at 230400
baud. The emulator says which packs it has found, times itself, and then
RT-11 begins:

```
RK0.DSK is the pack in drive 0
RK1.DSK is the pack in drive 1
...
RT-11SJ  V04.00C

.D 56=5015
...
.D 56=0

.
```

The `.` is RT-11's prompt. Ctrl-] leaves the terminal.

## 5. Make drive 1 the one files are on

Every time RT-11 has begun:

```
.@RK1:PASCAL
```

which makes drive 1 the one files are found on, and keeps RT-11's file
service, the USR, where it is: without that a small program stops with
`?PASCAL-F-No place to swap USR`.

## 6. Build the compiler, once

```
.@BUILD
```

assembles the 111 sources of the runtime library with RT-11's own MACRO,
makes a library of 110 of them, `PASLIB.OBJ`, and links the two passes of the
compiler with it, `PASS1.SAV` and `PASS2.SAV`. Every module says `ERRORS
DETECTED:  0`. On the board it takes four minutes and a quarter, about a
hundred million instructions, most of them MACRO's. It needs doing once for a
pack, and again for a pack made afresh. Until it is done, a compile stops at
its first line with `?KMON-F-File not found DK:PASS1.SAV`, PASS1 being the
compiler's first pass. Compiling, linking and running an example then takes
five seconds or so.

## 7. Compile and run the examples

Each example's command file compiles it, links it and runs it:

```
.@HELLO
.@TOUR
.@ROOTS
.@MAZE
```

`HELLO` says hello. `TOUR` goes through a little of everything: an array, a
record, an enumeration and a set of it, and procedures and functions that
recurse. `ROOTS` computes in REAL. `MAZE` is the kit's own, by Earl Chew: a
maze of 8 by 20 drawn in characters, and its way through, a different one each
time.

## 8. Your own program

A program is compiled in two passes, linked, and run:

```
.RUN PASS1
$- MINE.PAS INT DAT MINE.LST
.RUN PASS2
$- INT DAT MINE.OBJ
.LINK/BOTTOM:4000 MINE,PASLIB
.RUN MINE
```

`$` is the compiler's prompt, and the `-` is where its options go, and must be
there with none. `INT` and `DAT` are the files the first pass leaves the
second. PASS1 counts the lines on the terminal as it goes; it prints the
number of a line that has an error, says how many errors there were at the
end, and waits for RETURN after each, which its option `Z` turns off (`-Z
MINE.PAS ...`). With its option `L`, `MINE.LST` is a listing, in which an
error is marked under where it is, with its number; the numbers are in the
appendix of the user's guide, `pasdoc/pasgui.doc`. LINK's `/BOTTOM:4000`
leaves room for a stack: without it a program that recurses runs out of one
soon. A program linked so prompts with `$` for its arguments when it is run,
as the compiler's passes do, which PASS2's option `N` leaves out (`-N INT DAT
MINE.OBJ`).

The program can be put onto the pack by `scripts/pascal.py`, as step 2 says,
and the pack onto the card by `scripts/card.py`; the compiler is then built
again. Or it can be typed in on the PDP-11 with one of RT-11's editors, which
are on its own pack: `EDIT` edits by commands, and `KED` on the screen, with
the keypad of a VT100.

## What to know about NBS Pascal

It is Pascal as Jensen and Wirth's report has it, less a few things, with
extensions the user's guide describes. What trips one up:

- There is no mixed arithmetic. An integer is made a REAL with `float(i)`,
  and a REAL an integer with `trunc` or `round`.
- A set has at most 16 elements: a set of an enumeration, or of a subrange of
  16 integers. A set of integer constants, `[1, 3, 5]`, is error 398, "not
  yet implemented in NBS Pascal".
- `dispose` is not there; `mark` and `release` free what `new` took.
- A REAL is 32 bits, 24 of them its fraction, about seven decimal digits.
- `float` is a function of the compiler's, so a program cannot be called that.
- The library's `sin` and `cos` have the wrong sign in the fourth quadrant,
  for an argument between 3π/2 and 2π: sin(5) comes out 0.958924 where it is
  -0.958924. The fault is in the kit's `paslib/psinco.mac`, which makes 1 - y
  for the second and fourth quadrants alike and negates neither. SimH says
  the same. Until it is mended, sin(x) for x in that quadrant is -sin(2π - x).

## What was changed, and what was tested

The kit builds its library and its passes with command files that want RT-11
V5. `BUILD.COM` does what they do under V4, and `scripts/pascal.py` says how
in its comments: the monitor's MACRO and LIBRARY commands where they run the
programs, since a `^C` ends a command file under V4; every source assembled
after one line, `.ENABL GBL`, since one of them calls a routine it does not
declare; and two modules left out, one for virtual jobs, which RT-11's SJ
monitor has not, and one that calls what V4 has not. The examples' command
files run PASS1 with `-Z`, since a command file cannot press RETURN.

The talk with RT-11 that builds the compiler and compiles and runs the three
programs of [pascal/](pascal) is a test: `scripts/twin.sh -run Pascal ./rk11`
holds it with the emulator under Go and with SimH's PDP-11/40, and
`scripts/talk.py -talk pascal` with the board and SimH, and each compares what
the two consoles have said, byte for byte.
