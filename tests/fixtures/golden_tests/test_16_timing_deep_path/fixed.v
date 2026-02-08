module deep_math(
    input clk,
    input [7:0] a, b, c, d, e, f,
    output reg [7:0] result
);
    // Pipelined version - meets 100MHz timing
    reg [7:0] stage1_sum1, stage1_sum2, stage1_mult;
    reg [7:0] stage2_sum;
    
    always @(posedge clk) begin
        // Stage 1: Parallel operations
        stage1_sum1 <= a + b;
        stage1_sum2 <= c + d;
        stage1_mult <= a * b;
        
        // Stage 2: Combine stage 1 results
        stage2_sum <= e + f;
        
        // Stage 3: Final result
        result <= (stage1_sum1 + stage1_sum2) + (stage2_sum + stage1_mult);
    end
endmodule
