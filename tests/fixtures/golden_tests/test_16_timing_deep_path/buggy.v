module deep_math(
    input [7:0] a, b, c, d, e, f,
    output [7:0] result
);
    // Very deep combinational path - too slow for 100MHz
    // 6 additions + 1 multiply = ~16 logic levels
    assign result = ((a + b) + (c + d)) + ((e + f) + (a * b));
endmodule
