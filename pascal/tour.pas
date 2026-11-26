{ Copyright 2026 The p2-11 Authors. All rights reserved. }
{ Use of this source code is governed by a BSD-style }
{ license that can be found in the LICENSE file. }

{ What NBS Pascal has of the language, a little of each: an array, a }
{ record, an enumeration and a set of it, a procedure that recurses with a }
{ parameter passed by reference, and a function that recurses. }

program tour(output);
type colour = (red, green, blue);
     point = record x, y: integer end;
var i, n, count: integer;
    sieve: array [2..1000] of boolean;
    p: point;
    c: colour;
    s: set of colour;

procedure hanoi(n, a, b, c: integer; var moves: integer);
begin
  if n > 0 then begin
    hanoi(n - 1, a, c, b, moves);
    moves := moves + 1;
    hanoi(n - 1, c, b, a, moves)
  end
end;

function fact(n: integer): integer;
begin
  if n <= 1 then fact := 1 else fact := n * fact(n - 1)
end;

begin
  for i := 2 to 1000 do sieve[i] := true;
  count := 0;
  for i := 2 to 1000 do
    if sieve[i] then begin
      count := count + 1;
      n := i + i;
      while n <= 1000 do begin sieve[n] := false; n := n + i end
    end;
  writeln('primes below 1000: ', count:4);
  n := 0;
  hanoi(10, 1, 2, 3, n);
  writeln('moves for 10 discs: ', n:5);
  writeln('7! = ', fact(7):5);
  p.x := 3; p.y := 4;
  writeln('a point: ', p.x:2, p.y:2);
  s := [red, blue];
  count := 0;
  for c := red to blue do if c in s then count := count + 1;
  writeln('colours in the set: ', count:2)
end.
