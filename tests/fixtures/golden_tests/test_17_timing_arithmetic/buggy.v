module complex_alu(
    input [7:0] x, y, z,
    output [7:0] out
);
    // Multiple operations in one combinational path
    assign out = (x * y) + z;
endmodule
