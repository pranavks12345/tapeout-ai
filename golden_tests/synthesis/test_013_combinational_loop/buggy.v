module loop_circuit(
    input a,
    output b
);
    wire c;
    assign b = c & a;
    assign c = b | a;  // Creates combinational loop
endmodule
