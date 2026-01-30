module logic_unit(
    input [7:0] a, b,
    input unused_signal,
    output [7:0] result
);
    assign result = a + b;
endmodule
