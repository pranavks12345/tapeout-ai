module fsm_unreachable(
    input clk, rst, start,
    output reg busy
);
    reg [2:0] state;
    localparam S0=0, S1=1, S2=2, S3=3;
    
    always @(posedge clk) begin
        if (rst) state <= S0;
        else case(state)
            S0: if (start) state <= S1;
            S1: state <= S2;
            S2: state <= S0;
            // S3 is unreachable
        endcase
    end
endmodule
