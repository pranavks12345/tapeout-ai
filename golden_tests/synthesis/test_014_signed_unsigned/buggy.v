module comparator(
    input signed [7:0] a,
    input [7:0] b,
    output reg gt
);
    always @(*) begin
        gt = (a > b);  // Comparing signed with unsigned
    end
endmodule
