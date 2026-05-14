module c04_typedef_enum (
    input  logic clk,
    input  logic go,
    output logic done
);
    typedef enum logic [1:0] { IDLE = 2'b00, RUN = 2'b01, DONE = 2'b10 } state_t;
    state_t state_q, state_d;
    always_comb begin
        state_d = state_q;
        unique case (state_q)
            IDLE: if (go) state_d = RUN;
            RUN:           state_d = DONE;
            DONE:          state_d = IDLE;
            default:       state_d = IDLE;
        endcase
    end
    always_ff @(posedge clk) state_q <= state_d;
    assign done = (state_q == DONE);
endmodule
