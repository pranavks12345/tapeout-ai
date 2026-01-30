module alu(
    input [7:0] a, b,
    input [2:0] op,
    output reg [7:0] result
);
    always @(*) begin
        case(op)
            3'b000: result = a + b;
            3'b001: result = a - b;
            3'b010: result = a & b;
            // Missing other ops, creates latch
        endcase
    end
endmodule
