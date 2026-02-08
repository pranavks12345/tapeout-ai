module nested_ops(
    input clk,
    input [7:0] a, b, c, d,
    output reg [7:0] result
);
    // Split into pipeline stages
    reg [7:0] stage1_sum1, stage1_sum2;
    
    always @(posedge clk) begin
        // Stage 1
        stage1_sum1 <= a + b + c;
        stage1_sum2 <= a + c;
        
        // Stage 2
        result <= stage1_sum1 + d + stage1_sum2 + (b + d);
    end
endmodule
