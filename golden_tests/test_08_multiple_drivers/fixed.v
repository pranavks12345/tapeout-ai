module test(
    input a,
    input b,
    output result
);
    assign result = a & b;  // FIXED: Single assignment combining both
endmodule
