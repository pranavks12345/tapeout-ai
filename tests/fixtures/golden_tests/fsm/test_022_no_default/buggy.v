module fsm_no_default(
    input clk, rst,
    input [1:0] cmd,
    output reg [7:0] out
);
    reg [1:0] state;
    
    always @(posedge clk) begin
        case(state)
            2'b00: out <= 8'h00;
            2'b01: out <= 8'h01;
            2'b10: out <= 8'h02;
            // Missing default case
        endcase
    end
endmodule
