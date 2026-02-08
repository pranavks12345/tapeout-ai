module test(
    input clk,
    output reg DataValid  // Declared with capital letters
);
    always @(posedge clk) begin
        DataValid <= 1'b1;  // FIXED: Correct case
    end
endmodule
