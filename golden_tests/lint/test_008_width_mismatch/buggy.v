module shifter(
    input [7:0] data_in,
    output [3:0] data_out
);
    assign data_out = data_in;  // 8-bit to 4-bit
endmodule
