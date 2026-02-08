module fsm_reset(
    input clk, rst,
    output reg [1:0] state
);
    localparam IDLE=0, RUN=1, STOP=2;
    
    always @(posedge clk) begin
        if (rst)
            state <= RUN;  // Should reset to IDLE
        else
            state <= state + 1;
    end
endmodule
