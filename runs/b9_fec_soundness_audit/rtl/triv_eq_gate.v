module triv (input clk, input rst, input a, output reg q);
    // Equivalent: same behavior, restructured.
    wire next_q = rst ? 1'b0 : a;
    always @(posedge clk) q <= next_q;
endmodule
