{ Copyright 2026 The p2-11 Authors. All rights reserved. }
{ Use of this source code is governed by a BSD-style }
{ license that can be found in the LICENSE file. }

{ Square roots by Newton's method beside the library's, and logarithms: }
{ arithmetic in REAL, which the KE11-F does. NBS Pascal has no mixed }
{ arithmetic, so an integer is made a REAL with FLOAT. }

program roots(output);
var i: integer;
    x: real;

function newton(x: real): real;
var r, s: real;
begin
  r := x;
  repeat
    s := r;
    r := (r + x / r) / 2.0
  until abs(r - s) <= 1.0e-6 * r;
  newton := r
end;

begin
  writeln('  x     sqrt(x)   by Newton       ln(x)');
  for i := 1 to 10 do begin
    x := float(i);
    writeln(i:3, sqrt(x):12:6, newton(x):12:6, ln(x):12:6)
  end
end.
