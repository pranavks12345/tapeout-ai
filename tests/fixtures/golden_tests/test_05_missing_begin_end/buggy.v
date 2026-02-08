module test(
    input clk,
    output reg flag
);
    always @(posedge clk)
        flag <= 1;
        flag <= 0;  // ERROR: This is outside the always block!
endmodule
