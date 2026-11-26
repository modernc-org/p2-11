// Copyright 2026 The p2-11 Authors. All rights reserved.
// Use of this source code is governed by a BSD-style
// license that can be found in the LICENSE file.

package rk11

// What only the machine the emulator is written on can do: begin with a pack
// that is a file there, talk to what is on it, and have SimH do the same.
//
// This file is Go and no OctoGo. scripts/twin.sh puts it beside the twin of
// the package, and the board never sees it. Neither the pack nor SimH is
// part of the repository, and without them there is no test. P2_11_ROOT is
// where the repository is, which scripts/twin.sh says; the packs are
// guest/RK0.DSK there, guest/UNIX0.DSK and guest/PASCAL.DSK, and SimH
// tools/simh/BIN/pdp11.

import (
	"bytes"
	"context"
	"fmt"
	"os"
	"os/exec"
	"path/filepath"
	"regexp"
	"strconv"
	"strings"
	"testing"
	"time"

	"modernc.org/p2-11/dl11"
	"modernc.org/p2-11/kw11"
	"modernc.org/p2-11/mac"
	"modernc.org/p2-11/pdp11"
)

// A file is a pack that is a file of this machine, in memory.
type file struct {
	data []byte
}

func (f *file) Read(block uint32, p []byte) error {
	if block >= Blocks || int(block+1)*BlockSize > len(f.data) {
		return &errPack
	}
	copy(p, f.data[block*BlockSize:])
	return nil
}

func (f *file) Write(block uint32, p []byte) error {
	if block >= Blocks || int(block+1)*BlockSize > len(f.data) {
		return &errPack
	}
	copy(f.data[block*BlockSize:], p)
	return nil
}

// pause is how many instructions pass between what is waited for and what
// is typed: a quarter of a second of the board's.
const pause = 25000

// A line is what is waited for and what is typed when it has come. What is
// waited for ends with the prompt, so that nothing is typed into what the
// system is saying: it says what is typed when it is typed.
type line struct {
	cue, typed string
}

// rt11 is a talk with RT-11 V4, which begins by itself with a file of
// commands. A file is copied, compared with what it is a copy of, and
// deleted, and where it was is free again.
var rt11 = []line{
	{"D 56=0\r\n\r\n.", "DIR/BRIEF *.COM\r"},
	{"2820 Free blocks\r\n\r\n.", "SHOW CONFIGURATION\r"},
	{"No SYSGEN options enabled\r\n\r\n\r\n.", "COPY README.TXT X.TXT\r"},
	{"COPY README.TXT X.TXT\r\n\r\n.", "DIR X.TXT\r"},
	{"2784 Free blocks\r\n\r\n.", "DIFFERENCES README.TXT X.TXT\r"},
	{"differences found\r\n\r\n.", "DELETE/NOQUERY X.TXT\r"},
	{"DELETE/NOQUERY X.TXT\r\n\r\n.", "DIR/FULL X.TXT\r"},
	{"0 Files, 0 Blocks\r\n 2820 Free blocks\r\n\r\n.", "SHOW\r"},
	{"free slots\r\n\r\n\r\n.", ""},
}

// pascal is a talk with RT-11 V4 in which NBS Pascal is built on the pack in
// drive 1, which scripts/pascal.py makes of its kit, and the programs of
// pascal/ are compiled, linked and run, the last of them in the floating
// instruction set. The kit's maze, on the pack as well, is not run: it takes
// its seed from a sum of memory, the time of day among it. The packs are not
// compared afterwards: the library the talk makes has the time it was made
// at in it, and the swap file of RT-11 what memory held.
var pascal = []line{
	{"D 56=0\r\n\r\n.", "@RK1:BUILD\r"},
	{"PASS2 PASS2,PASLIB\r\n\r\n.", "@PASCAL\r"},
	{"SET USR NOSWAP\r\n\r\n.", "@HELLO\r"},
	{"hello, world\r\n\r\n.", "@TOUR\r"},
	{"colours in the set:  2\r\n\r\n.", "@ROOTS\r"},
	{" 10    3.162278    3.162278    2.302585\r\n\r\n.", ""},
}

// v6 is a talk with Unix V6, which begins with the kernel of SimH's kit that
// was made for the 11/40, on the kit's root pack with its free list mended,
// which CLAUDE.md tells of. A program is written, compiled and run. Nothing
// said depends on the time, which the two machines keep differently, nor on
// what a talk before it left: the compiler's temporary files give /tmp the
// time of the talk. The pack is not compared afterwards, every file read
// having its time of access written.
var v6 = []line{
	{"@", "rkunix.40\n"},
	{"login: ", "root\n"},
	{"# ", "ls /\n"},
	{"# ", "ls -l /lib\n"},
	{"# ", "cat /etc/passwd\n"},
	{"# ", "echo 'main(){printf(\"hello, world\\n\");}' > hello.c\n"},
	{"# ", "cat hello.c\n"},
	{"# ", "cc hello.c\n"},
	{"# ", "a.out\n"},
	{"# ", "rm hello.c a.out\n"},
	{"# ", "sum /etc/passwd\n"},
	{"# ", "sync\n"}, // what is still in the buffers goes to the pack before the next load resets the board
	{"# ", "sync\n"},
	{"# ", ""},
}

// guest answers the pack of that name, or skips the test if there is none.
func guest(t *testing.T, name string) []byte {
	data, err := os.ReadFile(filepath.Join(os.Getenv("P2_11_ROOT"), "guest", name))
	if err != nil {
		t.Skip("no pack to begin with: ", err)
	}
	if len(data) != Blocks*BlockSize {
		t.Fatalf("%s is of %d bytes, and a pack has %d", name, len(data), Blocks*BlockSize)
	}
	return data
}

// here has the machine under test begin with the packs, in drives 0 and on,
// and holds the talk with it. It answers what the console has said, and
// leaves the packs as the talk has left them. This test is all the cogs
// there are: for every 2000 instructions a cycle of the line passes, and
// what the console has to say leaves.
func here(t *testing.T, talk []line, packs ...[]byte) []byte {
	var (
		machine pdp11.Machine
		console dl11.Line
		clock   kw11.Clock
		disk    Controller
		said    bytes.Buffer
	)
	machine.Memory(make([]uint16, pdp11.MaxWords)) // all there is, as SimH is given
	console.Pace(&machine, 1000)
	disk.Connect(&machine, 0)
	for i, pack := range packs {
		disk.Attach(i, &file{pack}, false)
	}
	if !machine.Attach(&clock, 0o177546, kw11.Size, 6) ||
		!machine.Attach(&disk, 0o177400, Size, 5) ||
		!machine.Attach(&console, 0o177560, dl11.Size, 4) {
		t.Fatal("no room on the bus")
	}
	machine.Reset()
	machine.Load(mac.BootAt, mac.Boot[:])
	machine.R[7] = mac.BootStart

	from := 0
	for _, l := range talk {
		for n := 0; ; n++ {
			if i := bytes.Index(said.Bytes()[from:], []byte(l.cue)); i >= 0 {
				from += i + len(l.cue)
				break
			}
			state := machine.Run(2000)
			clock.Tick()
			for console.Pending() {
				said.WriteByte(console.Next() & 0x7f)
				console.Sent()
			}
			if state == pdp11.Halted || state == pdp11.Faulted || n == 200000 {
				t.Errorf("waiting for %q: state %d, PC %06o, after %d instructions",
					l.cue, state, machine.R[7], machine.Count)
				return said.Bytes()
			}
		}
		// Not at once: a program that has just prompted may still be
		// setting up its terminal, and what comes before that is flushed.
		// A person takes longer than these instructions do.
		for n := 0; n < pause/2000; n++ {
			machine.Run(2000)
			clock.Tick()
			for console.Pending() {
				said.WriteByte(console.Next() & 0x7f)
				console.Sent()
			}
		}
		for i := 0; i < len(l.typed); i++ {
			console.Put(l.typed[i])
		}
	}
	if console.Lost != 0 {
		t.Errorf("%d characters that were typed are lost", console.Lost)
	}
	t.Logf("%d instructions", machine.Count)
	return said.Bytes()
}

// there has the PDP-11/40 of SimH begin with the packs and holds the talk
// with it. It answers what the console has said, and leaves the packs as the
// talk has left them.
func there(t *testing.T, talk []line, packs ...[]byte) []byte {
	simh := filepath.Join(os.Getenv("P2_11_ROOT"), "tools", "simh", "BIN", "pdp11")
	if _, err := os.Stat(simh); err != nil {
		t.Skip("no SimH to compare with: ", err)
	}
	dir := t.TempDir()
	images := make([]string, len(packs))
	for i, pack := range packs {
		images[i] = filepath.Join(dir, fmt.Sprintf("rk%d.dsk", i))
		if err := os.WriteFile(images[i], pack, 0o600); err != nil {
			t.Fatal(err)
		}
	}
	lines := []string{"set cpu 11/40", "set cpu 256K", "set cpu fis"} // 248 KB, all an 11/40 can have, and its FIS
	for _, device := range strings.Fields("rha ptr ptp lpt dz rl hk rx rp rq tm tq rom") {
		lines = append(lines, "set "+device+" disabled")
	}
	for n := len(packs); n < 8; n++ {
		lines = append(lines, fmt.Sprintf("set rk%d disabled", n))
	}
	for i, image := range images {
		lines = append(lines, fmt.Sprintf("attach rk%d %s", i, image))
	}
	for _, l := range talk {
		then := "echo #END; exit"
		if l.typed != "" {
			then = "send " + strconv.Quote(l.typed) + "; go"
		}
		lines = append(lines, "expect "+strconv.Quote(l.cue)+" "+then)
	}
	lines = append(lines, "echo #START", "boot rk0", "exit")
	ini := filepath.Join(dir, "talk.ini")
	if err := os.WriteFile(ini, []byte(strings.Join(lines, "\n")+"\n"), 0o600); err != nil {
		t.Fatal(err)
	}

	ctx, cancel := context.WithTimeout(context.Background(), 3*time.Minute)
	defer cancel()
	out, err := exec.CommandContext(ctx, simh, ini).Output()
	_, body, begun := bytes.Cut(out, []byte("#START\n"))
	if err != nil || !begun || !bytes.Contains(body, []byte("#END")) {
		t.Fatalf("SimH: %v, and it said\n%s", err, out)
	}

	// SimH says what it does when something has come that it waited for,
	// and says it where the console is.
	body = regexp.MustCompile(regexp.QuoteMeta(ini)+`-\d+> [^\n]*\n`).ReplaceAll(body, nil)
	body, _, _ = bytes.Cut(body, []byte("#END"))
	for i := range body {
		body[i] &= 0x7f
	}
	for i, image := range images {
		left, err := os.ReadFile(image)
		if err != nil || len(left) < len(packs[i]) {
			t.Fatalf("the pack SimH has left in drive %d: %d bytes, %v", i, len(left), err)
		}
		copy(packs[i], left)
	}
	return body
}

// differ fails the test if the two differ, and says where.
func differ(t *testing.T, what string, here, there []byte, around int) {
	if bytes.Equal(here, there) {
		return
	}
	i := 0
	for i < len(here) && i < len(there) && here[i] == there[i] {
		i++
	}
	from := max(i-around, 0)
	t.Errorf("%s: %d bytes here and %d in SimH, which differ at %d\nhere:    %q\nin SimH: %q",
		what, len(here), len(there), i,
		here[from:min(i+around, len(here))], there[from:min(i+around, len(there))])
}

func TestRT11(t *testing.T) {
	pack := guest(t, "RK0.DSK")
	ours := bytes.Clone(pack)
	theirs := bytes.Clone(pack)
	said := here(t, rt11, ours)
	if t.Failed() {
		t.Fatalf("the console has said:\n%s", said)
	}

	// The system begins with sending a terminal that is slow what gives it
	// time, which SimH leaves out.
	said = bytes.ReplaceAll(said, []byte{0}, nil)
	differ(t, "what the console has said", said, there(t, rt11, theirs), 60)
	differ(t, "the pack after the talk", ours, theirs, 16)
	if bytes.Equal(ours, pack) {
		t.Error("nothing was written to the pack")
	}
	t.Logf("the console has said:\n%s", said)
}

func TestPascal(t *testing.T) {
	rt11 := guest(t, "RK0.DSK")
	nbs := guest(t, "PASCAL.DSK")
	said := here(t, pascal, bytes.Clone(rt11), bytes.Clone(nbs))
	if t.Failed() {
		t.Fatalf("the console has said:\n%s", said)
	}
	said = bytes.ReplaceAll(said, []byte{0}, nil)
	differ(t, "what the console has said", said, there(t, pascal, bytes.Clone(rt11), bytes.Clone(nbs)), 60)
	t.Logf("the console has said:\n%s", said)
}

func TestV6(t *testing.T) {
	pack := guest(t, "UNIX0.DSK")
	said := here(t, v6, bytes.Clone(pack))
	if t.Failed() {
		t.Fatalf("the console has said:\n%s", said)
	}
	said = bytes.ReplaceAll(said, []byte{0}, nil)
	differ(t, "what the console has said", said, there(t, v6, bytes.Clone(pack)), 60)
	t.Logf("the console has said:\n%s", said)
}
