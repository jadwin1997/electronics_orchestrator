// Demonstration geometry only; validate against real board and connectors before use.
board_x = 60; board_y = 40; board_z = 1.6;
wall = 2; floor_thickness = 2; clearance = 1;
inner_x = board_x + 2*clearance;
inner_y = board_y + 2*clearance;
difference() {
  cube([inner_x+2*wall, inner_y+2*wall, floor_thickness+board_z+5]);
  translate([wall, wall, floor_thickness]) cube([inner_x, inner_y, board_z+6]);
}
