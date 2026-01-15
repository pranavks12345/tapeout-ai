module test(
    input clk,
    output reg DataValid  // Declared with capital letters
);
    always @(posedge clk) begin
        datavalid <= 1'b1;  // ERROR: Wrong case (all lowercase)
    end
endmodule
