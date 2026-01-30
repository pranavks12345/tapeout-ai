module fsm_latch(
    input clk,
    input [1:0] state,
    output reg [3:0] decode
);
    always @(*) begin
        case(state)
            2'b00: decode = 4'b0001;
            2'b01: decode = 4'b0010;
            // Missing other states, creates latch
        endcase
    end
endmodule
