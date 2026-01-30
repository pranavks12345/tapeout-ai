module comblogic(
    input a, b, c,
    output reg out
);
    always @(a, b) begin  // Missing 'c' in sensitivity list
        out = a & b & c;
    end
endmodule
