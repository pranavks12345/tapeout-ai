module fsm_simple(
    input clk, rst, go,
    output reg done
);
    reg [1:0] state;
    localparam IDLE = 2'b00, ACTIVE = 2'b01, DONE = 2'b10;
    
    always @(posedge clk) begin
        if (rst)
            state <= IDLE;
        else
            case(state)
                IDLE: if (go) state <= ACTIVE;
                ACTIVE: state <= DONE;
                // Missing DONE state transition
            endcase
    end
endmodule
