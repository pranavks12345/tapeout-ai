module adder(
    input [7:0] a,
    input [7:0] b,
    output [7:0] sum
);
    assign sum = a + b + carry;  // ERROR: 'carry' is not defined
endmodule
