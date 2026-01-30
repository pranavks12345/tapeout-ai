module mux2to1(
    input a, b, sel,
    output reg out
);
    always @(*) begin
        if (sel)
            out = a;
        else
            out = b;
    // Missing 'end'
endmodule
