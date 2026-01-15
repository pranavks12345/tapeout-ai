module test(
    input a,
    input b,
    output result
);
    assign result = a;
    assign result = b;  // ERROR: result is driven twice!
endmodule
