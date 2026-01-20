module complex_alu(
    input clk,
    input [7:0] x, y, z,
    output reg [7:0] out
);
    // Pipelined: multiply in stage 1, add in stage 2
    reg [7:0] mult_result;
    
    always @(posedge clk) begin
        mult_result <= x * y;
        out <= mult_result + z;
    end
endmodule
