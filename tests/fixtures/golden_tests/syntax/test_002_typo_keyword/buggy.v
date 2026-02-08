module adder(
    input [7:0] a, b,
    output [7:0] sum
);
    asign sum = a + b;  // Should be 'assign'
endmodule
