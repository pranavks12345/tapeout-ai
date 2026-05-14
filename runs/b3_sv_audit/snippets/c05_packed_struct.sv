module c05_packed_struct (
    input  logic        clk,
    input  logic [15:0] in_word,
    output logic [7:0]  hi,
    output logic [7:0]  lo
);
    typedef struct packed {
        logic [7:0] hi;
        logic [7:0] lo;
    } word_t;
    word_t w_q;
    always_ff @(posedge clk) w_q <= word_t'(in_word);
    assign hi = w_q.hi;
    assign lo = w_q.lo;
endmodule
