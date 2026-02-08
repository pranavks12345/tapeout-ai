module test(
    input clk,
    output reg flag
);
    always @(posedge clk) begin  // FIXED: Added begin
        flag <= 1;
        flag <= 0;
    end  // FIXED: Added end
endmodule
