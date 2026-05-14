// B3D synthetic fixture — small SV FSM with typedef enum, unique case,
// always_ff/always_comb. Control logic only.
//
// Behavior:
//   S_IDLE  → if go_i,   next = S_RUN
//   S_RUN   → if done_i, next = S_WAIT
//   S_WAIT  → next = S_IDLE
// busy_o is high whenever state != S_IDLE.
module simple_fsm (
    input  logic       clk_i,
    input  logic       rst_ni,
    input  logic       go_i,
    input  logic       done_i,
    output logic       busy_o,
    output logic [1:0] state_o
);
    typedef enum logic [1:0] {
        S_IDLE = 2'b00,
        S_RUN  = 2'b01,
        S_WAIT = 2'b10
    } state_e;

    state_e state_q, state_d;

    always_comb begin
        state_d = state_q;
        unique case (state_q)
            S_IDLE: if (go_i)   state_d = S_RUN;
            S_RUN:  if (done_i) state_d = S_WAIT;
            S_WAIT:             state_d = S_IDLE;
            default:            state_d = S_IDLE;
        endcase
    end

    always_ff @(posedge clk_i or negedge rst_ni) begin
        if (!rst_ni) state_q <= S_IDLE;
        else         state_q <= state_d;
    end

    assign busy_o  = (state_q != S_IDLE);
    assign state_o = state_q;
endmodule
