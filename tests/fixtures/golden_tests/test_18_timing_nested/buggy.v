module nested_ops(
    input [7:0] a, b, c, d,
    output [7:0] result
);
    // Deeply nested operations
    assign result = ((a + b) + c) + d + ((a + c) + (b + d));
endmodule
