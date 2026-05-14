// B3D synthetic fixture — small synchronous FIFO with unpacked memory,
// parameterised width and depth, dual pointers with wrap bit for
// full/empty distinction. Control + datapath.
module simple_fifo #(
    parameter int WIDTH = 8,
    parameter int DEPTH = 4
) (
    input  logic              clk_i,
    input  logic              rst_ni,
    input  logic              push_i,
    input  logic              pop_i,
    input  logic [WIDTH-1:0]  data_i,
    output logic [WIDTH-1:0]  data_o,
    output logic              full_o,
    output logic              empty_o
);
    localparam int PTR_W = $clog2(DEPTH);

    logic [WIDTH-1:0] mem [DEPTH];
    logic [PTR_W:0]   wr_ptr_q, rd_ptr_q;

    wire do_push = push_i & ~full_o;
    wire do_pop  = pop_i  & ~empty_o;

    always_ff @(posedge clk_i or negedge rst_ni) begin
        if (!rst_ni) begin
            wr_ptr_q <= '0;
            rd_ptr_q <= '0;
        end else begin
            if (do_push) wr_ptr_q <= wr_ptr_q + 1'b1;
            if (do_pop)  rd_ptr_q <= rd_ptr_q + 1'b1;
        end
    end

    always_ff @(posedge clk_i) begin
        if (do_push) mem[wr_ptr_q[PTR_W-1:0]] <= data_i;
    end

    assign data_o  = mem[rd_ptr_q[PTR_W-1:0]];
    assign empty_o = (wr_ptr_q == rd_ptr_q);
    assign full_o  = (wr_ptr_q[PTR_W] != rd_ptr_q[PTR_W]) &&
                     (wr_ptr_q[PTR_W-1:0] == rd_ptr_q[PTR_W-1:0]);
endmodule
