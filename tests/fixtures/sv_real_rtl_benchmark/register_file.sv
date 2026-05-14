// B3D synthetic fixture — small register file with R0 hard-wired to 0
// (RISC-V style), synchronous write, asynchronous read. Datapath.
module register_file #(
    parameter int N_REGS = 8,
    parameter int WIDTH  = 8
) (
    input  logic              clk_i,
    input  logic              rst_ni,
    input  logic              we_i,
    input  logic [2:0]        waddr_i,
    input  logic [WIDTH-1:0]  wdata_i,
    input  logic [2:0]        raddr_i,
    output logic [WIDTH-1:0]  rdata_o
);
    logic [WIDTH-1:0] mem [N_REGS];

    always_ff @(posedge clk_i or negedge rst_ni) begin
        if (!rst_ni) begin
            for (int i = 0; i < N_REGS; i++) mem[i] <= '0;
        end else if (we_i && waddr_i != 3'd0) begin
            mem[waddr_i] <= wdata_i;
        end
    end

    assign rdata_o = (raddr_i == 3'd0) ? '0 : mem[raddr_i];
endmodule
